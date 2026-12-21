BEGIN;

-- Running upgrade 48a8fe6d66ef -> 0d8301a51258

CREATE TABLE refresh_sessions (
    id UUID NOT NULL, 
    user_id INTEGER NOT NULL, 
    family_id UUID NOT NULL, 
    token_hash VARCHAR(64) NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    last_used_at TIMESTAMP WITH TIME ZONE, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    replaced_by_id UUID, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    FOREIGN KEY(replaced_by_id) REFERENCES refresh_sessions (id) ON DELETE SET NULL, 
    UNIQUE (token_hash)
);

CREATE INDEX ix_refresh_sessions_expires_at ON refresh_sessions (expires_at);

CREATE INDEX ix_refresh_sessions_family_id ON refresh_sessions (family_id);

CREATE INDEX ix_refresh_sessions_user_id ON refresh_sessions (user_id);

UPDATE alembic_version SET version_num='0d8301a51258' WHERE alembic_version.version_num = '48a8fe6d66ef';

COMMIT;

