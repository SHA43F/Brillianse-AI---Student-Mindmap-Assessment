BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE students (
    id VARCHAR(80) NOT NULL, 
    version INTEGER NOT NULL, 
    profile JSON NOT NULL, 
    PRIMARY KEY (id)
);

CREATE TABLE assessments (
    student_id VARCHAR(80) NOT NULL, 
    id VARCHAR(36) NOT NULL, 
    external_id VARCHAR(100) NOT NULL, 
    revision INTEGER NOT NULL, 
    occurred_at VARCHAR(40) NOT NULL, 
    kind VARCHAR(16) NOT NULL, 
    fingerprint VARCHAR(64) NOT NULL, 
    active BOOLEAN NOT NULL, 
    rules JSON NOT NULL, 
    PRIMARY KEY (student_id, id), 
    FOREIGN KEY(student_id) REFERENCES students (id), 
    UNIQUE (student_id, external_id, fingerprint), 
    UNIQUE (student_id, external_id, revision)
);

CREATE UNIQUE INDEX uq_active_assessment ON assessments (student_id, external_id) WHERE active IS TRUE;

CREATE TABLE profile_revisions (
    student_id VARCHAR(80) NOT NULL, 
    version INTEGER NOT NULL, 
    created_at VARCHAR(40) NOT NULL, 
    reason VARCHAR(120) NOT NULL, 
    snapshot JSON NOT NULL, 
    PRIMARY KEY (student_id, version), 
    FOREIGN KEY(student_id) REFERENCES students (id)
);

CREATE TABLE attempts (
    student_id VARCHAR(80) NOT NULL, 
    id VARCHAR(36) NOT NULL, 
    assessment_id VARCHAR(36) NOT NULL, 
    slot VARCHAR(80) NOT NULL, 
    family VARCHAR(100) NOT NULL, 
    subject VARCHAR(80) NOT NULL, 
    concept VARCHAR(120), 
    cohort VARCHAR(100) NOT NULL, 
    payload JSON NOT NULL, 
    image_key VARCHAR(200), 
    image_hash VARCHAR(64), 
    PRIMARY KEY (student_id, id), 
    FOREIGN KEY(student_id, assessment_id) REFERENCES assessments (student_id, id), 
    UNIQUE (student_id, assessment_id, slot)
);

CREATE TABLE recommendations (
    student_id VARCHAR(80) NOT NULL, 
    id VARCHAR(36) NOT NULL, 
    profile_version INTEGER NOT NULL, 
    fingerprint VARCHAR(64) NOT NULL, 
    payload JSON NOT NULL, 
    created_at VARCHAR(40) NOT NULL, 
    PRIMARY KEY (student_id, id), 
    FOREIGN KEY(student_id, profile_version) REFERENCES profile_revisions (student_id, version), 
    UNIQUE (student_id, profile_version, fingerprint)
);

CREATE TABLE observations (
    student_id VARCHAR(80) NOT NULL, 
    id VARCHAR(36) NOT NULL, 
    revision INTEGER NOT NULL, 
    attempt_id VARCHAR(36) NOT NULL, 
    label VARCHAR(80) NOT NULL, 
    polarity VARCHAR(10) NOT NULL, 
    claim JSON NOT NULL, 
    verification VARCHAR(30) NOT NULL, 
    origin VARCHAR(30) NOT NULL, 
    current BOOLEAN NOT NULL, 
    restricted BOOLEAN NOT NULL, 
    created_at VARCHAR(40) NOT NULL, 
    PRIMARY KEY (student_id, id, revision), 
    CHECK (polarity IN ('support','counter')), 
    FOREIGN KEY(student_id, attempt_id) REFERENCES attempts (student_id, id)
);

CREATE INDEX ix_observation_attempt ON observations (student_id, attempt_id);

CREATE UNIQUE INDEX uq_current_observation ON observations (student_id, id) WHERE current IS TRUE;

CREATE TABLE disputes (
    student_id VARCHAR(80) NOT NULL, 
    id VARCHAR(36) NOT NULL, 
    observation_id VARCHAR(36) NOT NULL, 
    observation_revision INTEGER NOT NULL, 
    reason TEXT NOT NULL, 
    status VARCHAR(30) NOT NULL, 
    decisions JSON NOT NULL, 
    created_at VARCHAR(40) NOT NULL, 
    PRIMARY KEY (student_id, id), 
    FOREIGN KEY(student_id, observation_id, observation_revision) REFERENCES observations (student_id, id, revision)
);

CREATE UNIQUE INDEX uq_open_dispute ON disputes (student_id, observation_id, observation_revision) WHERE status IN ('pending', 'more_evidence');

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING alembic_version.version_num;

-- Running upgrade 0001 -> 0002_corrective_evidence

ALTER TABLE disputes ADD COLUMN corrective_note TEXT;

ALTER TABLE disputes ADD COLUMN evidence_key VARCHAR(200);

ALTER TABLE disputes ADD COLUMN evidence_hash VARCHAR(64);

UPDATE alembic_version SET version_num='0002_corrective_evidence' WHERE alembic_version.version_num = '0001';

COMMIT;

