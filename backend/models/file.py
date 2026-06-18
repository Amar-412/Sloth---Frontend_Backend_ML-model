from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from database import Base


class File(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    stored_name = Column(String(255), unique=True, nullable=False, index=True)
    file_type = Column(String(20), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    file_path = Column(String(512), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    content = Column(Text, nullable=True)
    graph_data = Column(Text, nullable=True)
    document_summary = Column(Text, nullable=True)
    document_type = Column(Text, nullable=True)
    document_topics = Column(Text, nullable=True)
    document_purpose = Column(Text, nullable=True)
    document_entities = Column(Text, nullable=True)
    processing_status = Column(String(20), nullable=True, default="uploading")
    structured_output = Column(Text, nullable=True)
    analysis_metadata = Column(Text, nullable=True)
    analysis_status = Column(String(20), nullable=True, default="pending")

    user = relationship("User", back_populates="files")
    chats = relationship("Chat", back_populates="file", cascade="all, delete-orphan")
    chunks = relationship("FileChunk", back_populates="file", cascade="all, delete-orphan")
    analyses = relationship(
        "DocumentAnalysis",
        back_populates="file",
        cascade="all, delete-orphan",
    )
