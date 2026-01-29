from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.db import Base


class Command(Base):
    __tablename__ = "commands"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), unique=True, nullable=False, index=True)
    path = Column(String(1024), nullable=False)
    description = Column(Text)
    indexed_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    subcommands = relationship("Subcommand", back_populates="command", cascade="all, delete-orphan")
    options = relationship("CommandOption", back_populates="command", cascade="all, delete-orphan")


class Subcommand(Base):
    __tablename__ = "subcommands"

    id = Column(Integer, primary_key=True, index=True)
    command_id = Column(Integer, ForeignKey("commands.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text)

    # Relationships
    command = relationship("Command", back_populates="subcommands")
    options = relationship("CommandOption", back_populates="subcommand", cascade="all, delete-orphan")


class CommandOption(Base):
    __tablename__ = "command_options"

    id = Column(Integer, primary_key=True, index=True)
    command_id = Column(Integer, ForeignKey("commands.id", ondelete="CASCADE"), nullable=False)
    subcommand_id = Column(Integer, ForeignKey("subcommands.id", ondelete="CASCADE"), nullable=True)
    short_flag = Column(String(10), nullable=True)
    long_flag = Column(String(100), nullable=True, index=True)
    description = Column(Text)
    takes_value = Column(Boolean, default=False, nullable=False)

    # Relationships
    command = relationship("Command", back_populates="options")
    subcommand = relationship("Subcommand", back_populates="options")
