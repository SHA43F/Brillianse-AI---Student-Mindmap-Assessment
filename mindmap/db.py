"""Portable relational schema. SQLite is a local convenience; PostgreSQL is deployment target."""
import os
from sqlalchemy import (MetaData, Table, Column, String, Integer, Text, JSON, Boolean,
                        ForeignKeyConstraint, UniqueConstraint, CheckConstraint, Index, create_engine, event)
metadata=MetaData()
S=lambda name,n=160,**kw: Column(name,String(n),**kw)
students=Table('students',metadata,S('id',80,primary_key=True),Column('version',Integer,nullable=False,default=0),Column('profile',JSON,nullable=False,default=dict))
assessments=Table('assessments',metadata,S('student_id',80,primary_key=True),S('id',36,primary_key=True),S('external_id',100,nullable=False),Column('revision',Integer,nullable=False),S('occurred_at',40,nullable=False),S('kind',16,nullable=False),S('fingerprint',64,nullable=False),Column('active',Boolean,nullable=False),Column('rules',JSON,nullable=False),ForeignKeyConstraint(['student_id'],['students.id']),UniqueConstraint('student_id','external_id','revision'),UniqueConstraint('student_id','external_id','fingerprint'))
# One active assessment revision is enforced by the locked service transaction; PostgreSQL/SQLite partial index adds defense.
Index('uq_active_assessment',assessments.c.student_id,assessments.c.external_id,unique=True,sqlite_where=assessments.c.active.is_(True),postgresql_where=assessments.c.active.is_(True))
attempts=Table('attempts',metadata,S('student_id',80,primary_key=True),S('id',36,primary_key=True),S('assessment_id',36,nullable=False),S('slot',80,nullable=False),S('family',100,nullable=False),S('subject',80,nullable=False),S('concept',120),S('cohort',100,nullable=False),Column('payload',JSON,nullable=False),S('image_key',200),S('image_hash',64),ForeignKeyConstraint(['student_id','assessment_id'],['assessments.student_id','assessments.id']),UniqueConstraint('student_id','assessment_id','slot'))
observations=Table('observations',metadata,S('student_id',80,primary_key=True),S('id',36,primary_key=True),Column('revision',Integer,primary_key=True),S('attempt_id',36,nullable=False),S('label',80,nullable=False),S('polarity',10,nullable=False),Column('claim',JSON,nullable=False),S('verification',30,nullable=False),S('origin',30,nullable=False),Column('current',Boolean,nullable=False),Column('restricted',Boolean,nullable=False,default=False),Column('created_at',String(40),nullable=False),ForeignKeyConstraint(['student_id','attempt_id'],['attempts.student_id','attempts.id']),CheckConstraint("polarity IN ('support','counter')"))
Index('uq_current_observation',observations.c.student_id,observations.c.id,unique=True,sqlite_where=observations.c.current.is_(True),postgresql_where=observations.c.current.is_(True))
Index('ix_observation_attempt',observations.c.student_id,observations.c.attempt_id)
profiles=Table('profile_revisions',metadata,S('student_id',80,primary_key=True),Column('version',Integer,primary_key=True),Column('created_at',String(40),nullable=False),S('reason',120,nullable=False),Column('snapshot',JSON,nullable=False),ForeignKeyConstraint(['student_id'],['students.id']))
disputes=Table('disputes',metadata,S('student_id',80,primary_key=True),S('id',36,primary_key=True),S('observation_id',36,nullable=False),Column('observation_revision',Integer,nullable=False),Column('reason',Text,nullable=False),Column('corrective_note',Text),S('evidence_key',200),S('evidence_hash',64),S('status',30,nullable=False),Column('decisions',JSON,nullable=False,default=list),Column('created_at',String(40),nullable=False),ForeignKeyConstraint(['student_id','observation_id','observation_revision'],['observations.student_id','observations.id','observations.revision']))
Index('uq_open_dispute',disputes.c.student_id,disputes.c.observation_id,disputes.c.observation_revision,unique=True,sqlite_where=disputes.c.status.in_(['pending','more_evidence']),postgresql_where=disputes.c.status.in_(['pending','more_evidence']))
recommendations=Table('recommendations',metadata,S('student_id',80,primary_key=True),S('id',36,primary_key=True),Column('profile_version',Integer,nullable=False),S('fingerprint',64,nullable=False),Column('payload',JSON,nullable=False),Column('created_at',String(40),nullable=False),ForeignKeyConstraint(['student_id','profile_version'],['profile_revisions.student_id','profile_revisions.version']),UniqueConstraint('student_id','profile_version','fingerprint'))

def engine_for(url=None):
    url=url or os.getenv('DATABASE_URL','sqlite:///mindmap.db')
    kwargs={'connect_args':{'check_same_thread':False}} if url.startswith('sqlite') else {}
    engine=create_engine(url,**kwargs)
    if url.startswith('sqlite'):
        @event.listens_for(engine,'connect')
        def foreign_keys(connection,record):
            connection.isolation_level=None
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute('PRAGMA busy_timeout=5000')
        @event.listens_for(engine,'begin')
        def begin_immediate(connection):
            connection.exec_driver_sql('BEGIN IMMEDIATE')
    return engine
