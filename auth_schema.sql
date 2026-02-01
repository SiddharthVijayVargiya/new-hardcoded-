-- =============================================
-- Authentication System - PostgreSQL Schema
-- For Financial Application with Role-Based Access
-- =============================================

-- Drop existing tables if any (for fresh setup)
DROP TABLE IF EXISTS login_audit CASCADE;
DROP TABLE IF EXISTS refresh_tokens CASCADE;
DROP TABLE IF EXISTS users CASCADE;

-- =============================================
-- Users Table
-- =============================================
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'client' CHECK (role IN ('admin', 'client')),
    is_active BOOLEAN DEFAULT TRUE,
    is_verified BOOLEAN DEFAULT FALSE,
    phone VARCHAR(15),
    failed_login_attempts INT DEFAULT 0,
    locked_until TIMESTAMP WITH TIME ZONE,
    last_login TIMESTAMP WITH TIME ZONE,
    password_changed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Index for faster email lookups
CREATE INDEX idx_users_email ON users (email);
CREATE INDEX idx_users_role ON users (role);

-- =============================================
-- Refresh Tokens Table (for session management)
-- =============================================
CREATE TABLE refresh_tokens (
    id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(255) NOT NULL,
    device_info VARCHAR(255),
    ip_address VARCHAR(45),
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    is_revoked BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Index for faster token lookups
CREATE INDEX idx_refresh_tokens_user ON refresh_tokens (user_id);
CREATE INDEX idx_refresh_tokens_hash ON refresh_tokens (token_hash);
CREATE INDEX idx_refresh_tokens_expires ON refresh_tokens (expires_at);

-- =============================================
-- Login Audit Table (security logging)
-- =============================================
CREATE TABLE login_audit (
    id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id) ON DELETE SET NULL,
    email VARCHAR(255) NOT NULL,
    ip_address VARCHAR(45),
    user_agent TEXT,
    status VARCHAR(20) NOT NULL CHECK (status IN ('success', 'failed', 'locked', 'blocked')),
    failure_reason VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Index for audit queries
CREATE INDEX idx_login_audit_user ON login_audit (user_id);
CREATE INDEX idx_login_audit_email ON login_audit (email);
CREATE INDEX idx_login_audit_created ON login_audit (created_at);
CREATE INDEX idx_login_audit_ip ON login_audit (ip_address);

-- =============================================
-- Auto-update updated_at trigger
-- =============================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- =============================================
-- Create Default Admin User
-- Password: Admin@123 (change immediately in production!)
-- =============================================
-- Note: Password hash will be inserted by the application
-- This is just a placeholder structure

-- =============================================
-- Useful Views
-- =============================================

-- Active sessions view
CREATE VIEW active_sessions AS
SELECT
    rt.id,
    u.id as user_id,
    u.email,
    u.full_name,
    u.role,
    rt.device_info,
    rt.ip_address,
    rt.created_at as session_started,
    rt.expires_at
FROM refresh_tokens rt
JOIN users u ON rt.user_id = u.id
WHERE rt.is_revoked = FALSE
AND rt.expires_at > CURRENT_TIMESTAMP;

-- Recent login attempts view
CREATE VIEW recent_login_attempts AS
SELECT
    la.id,
    la.email,
    u.full_name,
    la.ip_address,
    la.status,
    la.failure_reason,
    la.created_at
FROM login_audit la
LEFT JOIN users u ON la.user_id = u.id
ORDER BY la.created_at DESC
LIMIT 100;

-- =============================================
-- Security Functions
-- =============================================

-- Function to check if account is locked
CREATE OR REPLACE FUNCTION is_account_locked(user_email VARCHAR)
RETURNS BOOLEAN AS $$
DECLARE
    lock_time TIMESTAMP WITH TIME ZONE;
BEGIN
    SELECT locked_until INTO lock_time
    FROM users WHERE email = user_email;

    IF lock_time IS NULL THEN
        RETURN FALSE;
    END IF;

    RETURN lock_time > CURRENT_TIMESTAMP;
END;
$$ LANGUAGE plpgsql;

-- Function to increment failed login attempts
CREATE OR REPLACE FUNCTION increment_failed_login(user_email VARCHAR)
RETURNS VOID AS $$
DECLARE
    attempts INT;
    max_attempts INT := 5;
    lockout_minutes INT := 15;
BEGIN
    UPDATE users
    SET failed_login_attempts = failed_login_attempts + 1
    WHERE email = user_email
    RETURNING failed_login_attempts INTO attempts;

    -- Lock account after max attempts
    IF attempts >= max_attempts THEN
        UPDATE users
        SET locked_until = CURRENT_TIMESTAMP + (lockout_minutes || ' minutes')::INTERVAL
        WHERE email = user_email;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- Function to reset failed login attempts on successful login
CREATE OR REPLACE FUNCTION reset_failed_login(user_email VARCHAR)
RETURNS VOID AS $$
BEGIN
    UPDATE users
    SET failed_login_attempts = 0,
        locked_until = NULL,
        last_login = CURRENT_TIMESTAMP
    WHERE email = user_email;
END;
$$ LANGUAGE plpgsql;

-- Function to cleanup expired tokens (run periodically)
CREATE OR REPLACE FUNCTION cleanup_expired_tokens()
RETURNS INT AS $$
DECLARE
    deleted_count INT;
BEGIN
    DELETE FROM refresh_tokens
    WHERE expires_at < CURRENT_TIMESTAMP OR is_revoked = TRUE;

    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- =============================================
-- Row Level Security (RLS) - Optional but recommended
-- =============================================

-- Enable RLS on sensitive tables
-- ALTER TABLE users ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE refresh_tokens ENABLE ROW LEVEL SECURITY;

-- Policy examples (uncomment if using RLS):
-- CREATE POLICY users_self_access ON users FOR ALL USING (id = current_user_id());
-- CREATE POLICY admin_full_access ON users FOR ALL USING (current_user_role() = 'admin');

COMMENT ON TABLE users IS 'User accounts with role-based access control';
COMMENT ON TABLE refresh_tokens IS 'JWT refresh tokens for session management';
COMMENT ON TABLE login_audit IS 'Audit trail for all login attempts';
