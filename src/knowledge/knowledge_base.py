"""
Knowledge Base for DevOps AI Agent self-learning.
Uses ChromaDB for vector storage and PostgreSQL for metadata.
"""

import json
import hashlib
from typing import Any
from datetime import datetime
from dataclasses import dataclass
import structlog

import chromadb
from chromadb.config import Settings as ChromaSettings
from sqlalchemy import create_engine, Column, String, Integer, Boolean, DateTime, Text, Float
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.dialects.postgresql import JSONB

from config import get_settings

logger = structlog.get_logger()
Base = declarative_base()


class KnowledgeEntry(Base):
    """SQLAlchemy model for knowledge entries metadata."""
    
    __tablename__ = "knowledge_entries"
    
    id = Column(String(64), primary_key=True)
    problem_hash = Column(String(64), index=True)
    problem = Column(Text, nullable=False)
    solution = Column(JSONB, nullable=False)
    app_branch = Column(String(255), index=True)
    success = Column(Boolean, default=True)
    success_count = Column(Integer, default=0)
    failure_count = Column(Integer, default=0)
    confidence_score = Column(Float, default=0.5)
    human_feedback = Column(Text, nullable=True)
    metadata = Column(JSONB, default={})
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


@dataclass
class SearchResult:
    """Result from knowledge base search."""
    
    id: str
    problem: str
    solution: list[dict[str, Any]]
    app_branch: str
    confidence_score: float
    similarity: float


class KnowledgeBase:
    """
    Knowledge Base for agent self-learning.
    
    Combines:
    - ChromaDB for semantic search (vector embeddings)
    - PostgreSQL for structured metadata and statistics
    """
    
    def __init__(self):
        self.settings = get_settings().knowledge_base
        self.logger = logger.bind(component="knowledge_base")
        
        # Initialize ChromaDB
        self.chroma_client = chromadb.HttpClient(
            host=self.settings.chroma_host,
            port=self.settings.chroma_port,
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        
        # Initialize PostgreSQL
        self.engine = create_engine(self.settings.postgres_url)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        
        self.logger.info("Knowledge base initialized")
    
    def _get_collection(self, app_branch: str) -> chromadb.Collection:
        """Get or create ChromaDB collection for an app branch."""
        collection_name = f"{self.settings.chroma_collection}_{app_branch}".replace("/", "_")
        return self.chroma_client.get_or_create_collection(
            name=collection_name,
            metadata={"app_branch": app_branch}
        )
    
    def _generate_id(self, problem: str, app_branch: str) -> str:
        """Generate unique ID for a knowledge entry."""
        content = f"{problem}:{app_branch}:{datetime.utcnow().isoformat()}"
        return hashlib.sha256(content.encode()).hexdigest()[:64]
    
    def _generate_problem_hash(self, problem: str) -> str:
        """Generate hash for problem deduplication."""
        # Normalize problem text
        normalized = " ".join(problem.lower().split())
        return hashlib.sha256(normalized.encode()).hexdigest()[:64]
    
    async def save(
        self,
        problem: str,
        solution: list[dict[str, Any]],
        app_branch: str,
        success: bool = True,
        human_feedback: str | None = None,
        metadata: dict[str, Any] | None = None
    ) -> str:
        """
        Save a problem-solution pair to the knowledge base.
        
        Args:
            problem: Description of the problem
            solution: List of actions taken to solve it
            app_branch: Application branch context
            success: Whether the solution was successful
            human_feedback: Optional feedback from human operator
            metadata: Additional metadata
            
        Returns:
            ID of the saved entry
        """
        entry_id = self._generate_id(problem, app_branch)
        problem_hash = self._generate_problem_hash(problem)
        
        # Calculate initial confidence score
        confidence = 0.7 if success else 0.3
        if human_feedback:
            confidence = 0.9 if success else 0.1  # Human feedback has higher weight
        
        # Save to ChromaDB for semantic search
        collection = self._get_collection(app_branch)
        collection.add(
            ids=[entry_id],
            documents=[problem],
            metadatas=[{
                "app_branch": app_branch,
                "success": success,
                "confidence_score": confidence,
                "has_human_feedback": human_feedback is not None
            }]
        )
        
        # Save to PostgreSQL for structured queries
        session = self.Session()
        try:
            # Check if similar problem exists
            existing = session.query(KnowledgeEntry).filter_by(
                problem_hash=problem_hash,
                app_branch=app_branch
            ).first()
            
            if existing:
                # Update existing entry
                if success:
                    existing.success_count += 1
                else:
                    existing.failure_count += 1
                
                # Recalculate confidence
                total = existing.success_count + existing.failure_count
                existing.confidence_score = existing.success_count / total
                
                if human_feedback:
                    existing.human_feedback = human_feedback
                    existing.confidence_score = 0.9 if success else 0.1
                
                existing.solution = solution
                existing.updated_at = datetime.utcnow()
                entry_id = existing.id
            else:
                # Create new entry
                entry = KnowledgeEntry(
                    id=entry_id,
                    problem_hash=problem_hash,
                    problem=problem,
                    solution=solution,
                    app_branch=app_branch,
                    success=success,
                    success_count=1 if success else 0,
                    failure_count=0 if success else 1,
                    confidence_score=confidence,
                    human_feedback=human_feedback,
                    metadata=metadata or {}
                )
                session.add(entry)
            
            session.commit()
            
            self.logger.info(
                "Knowledge saved",
                entry_id=entry_id,
                app_branch=app_branch,
                success=success
            )
            
            return entry_id
            
        except Exception as e:
            session.rollback()
            self.logger.error(f"Failed to save knowledge: {e}")
            raise
        finally:
            session.close()
    
    async def search(
        self,
        query: str,
        app_branch: str,
        limit: int = 5,
        min_confidence: float = 0.3
    ) -> list[SearchResult]:
        """
        Search for similar problems and their solutions.
        
        Args:
            query: Problem description to search for
            app_branch: Application branch context
            limit: Maximum number of results
            min_confidence: Minimum confidence score filter
            
        Returns:
            List of matching knowledge entries
        """
        try:
            collection = self._get_collection(app_branch)
            
            # Search in ChromaDB
            results = collection.query(
                query_texts=[query],
                n_results=limit,
                where={"confidence_score": {"$gte": min_confidence}}
            )
            
            if not results["ids"] or not results["ids"][0]:
                return []
            
            # Get full entries from PostgreSQL
            session = self.Session()
            try:
                search_results = []
                
                for i, entry_id in enumerate(results["ids"][0]):
                    entry = session.query(KnowledgeEntry).filter_by(id=entry_id).first()
                    
                    if entry:
                        similarity = 1 - (results["distances"][0][i] if results["distances"] else 0)
                        search_results.append(SearchResult(
                            id=entry.id,
                            problem=entry.problem,
                            solution=entry.solution,
                            app_branch=entry.app_branch,
                            confidence_score=entry.confidence_score,
                            similarity=similarity
                        ))
                
                # Sort by combined score (similarity * confidence)
                search_results.sort(
                    key=lambda x: x.similarity * x.confidence_score,
                    reverse=True
                )
                
                return search_results
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Knowledge search failed: {e}")
            return []
    
    async def get_statistics(self, app_branch: str | None = None) -> dict[str, Any]:
        """Get statistics about the knowledge base."""
        session = self.Session()
        try:
            query = session.query(KnowledgeEntry)
            
            if app_branch:
                query = query.filter_by(app_branch=app_branch)
            
            entries = query.all()
            
            total = len(entries)
            successful = sum(1 for e in entries if e.success)
            with_feedback = sum(1 for e in entries if e.human_feedback)
            avg_confidence = sum(e.confidence_score for e in entries) / total if total > 0 else 0
            
            return {
                "total_entries": total,
                "successful_solutions": successful,
                "failed_solutions": total - successful,
                "entries_with_human_feedback": with_feedback,
                "average_confidence": avg_confidence,
                "app_branch": app_branch
            }
            
        finally:
            session.close()
    
    async def update_feedback(
        self,
        entry_id: str,
        success: bool,
        human_feedback: str | None = None
    ) -> bool:
        """
        Update an entry with human feedback.
        
        This is the key mechanism for human-in-the-loop learning.
        """
        session = self.Session()
        try:
            entry = session.query(KnowledgeEntry).filter_by(id=entry_id).first()
            
            if not entry:
                return False
            
            if success:
                entry.success_count += 1
            else:
                entry.failure_count += 1
            
            # Recalculate confidence with human feedback weight
            total = entry.success_count + entry.failure_count
            base_confidence = entry.success_count / total
            
            # Human feedback significantly affects confidence
            if human_feedback:
                entry.human_feedback = human_feedback
                entry.confidence_score = 0.9 if success else 0.1
            else:
                entry.confidence_score = base_confidence
            
            entry.updated_at = datetime.utcnow()
            session.commit()
            
            # Update ChromaDB metadata
            collection = self._get_collection(entry.app_branch)
            collection.update(
                ids=[entry_id],
                metadatas=[{
                    "app_branch": entry.app_branch,
                    "success": success,
                    "confidence_score": entry.confidence_score,
                    "has_human_feedback": human_feedback is not None
                }]
            )
            
            self.logger.info(
                "Knowledge feedback updated",
                entry_id=entry_id,
                success=success,
                new_confidence=entry.confidence_score
            )
            
            return True
            
        except Exception as e:
            session.rollback()
            self.logger.error(f"Failed to update feedback: {e}")
            return False
        finally:
            session.close()
