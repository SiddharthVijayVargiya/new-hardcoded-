-- =============================================
-- Activity Logger / Audit Trail System
-- Tracks all data interactions for security & monitoring
-- =============================================

-- Drop if exists for fresh setup
DROP TABLE IF EXISTS audit_logs CASCADE;

-- =============================================
-- Audit Logs Table
-- =============================================
CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,

    -- WHO
    user_id INT REFERENCES users(id) ON DELETE SET NULL,
    user_email VARCHAR(255),
    user_role VARCHAR(20),

    -- WHAT
    action VARCHAR(50) NOT NULL,  -- CREATE, READ, UPDATE, DELETE, SEARCH, LOGIN, LOGOUT, etc.
    resource_type VARCHAR(50) NOT NULL,  -- clients, users, etc.
    resource_id INT,  -- ID of the affected record

    -- CHANGES (for UPDATE operations)
    old_values JSONB,  -- Previous values before change
    new_values JSONB,  -- New values after change
    changed_fields TEXT[],  -- List of fields that changed

    -- WHEN
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,

    -- WHERE
    ip_address VARCHAR(45),
    user_agent TEXT,

    -- ADDITIONAL CONTEXT
    description TEXT,  -- Human-readable description
    request_path VARCHAR(255),  -- API endpoint called
    request_method VARCHAR(10),  -- GET, POST, PUT, DELETE
    response_status INT,  -- HTTP status code

    -- For search operations
    search_criteria JSONB,
    results_count INT
);

-- =============================================
-- Indexes for fast queries
-- =============================================
CREATE INDEX idx_audit_user ON audit_logs (user_id);
CREATE INDEX idx_audit_action ON audit_logs (action);
CREATE INDEX idx_audit_resource ON audit_logs (resource_type, resource_id);
CREATE INDEX idx_audit_created ON audit_logs (created_at DESC);
CREATE INDEX idx_audit_ip ON audit_logs (ip_address);

-- Composite index for common queries
CREATE INDEX idx_audit_user_action ON audit_logs (user_id, action, created_at DESC);

-- =============================================
-- Useful Views
-- =============================================

-- Recent activity view (last 24 hours)
CREATE OR REPLACE VIEW recent_activity AS
SELECT
    al.id,
    al.created_at,
    al.user_email,
    al.user_role,
    al.action,
    al.resource_type,
    al.resource_id,
    al.description,
    al.ip_address,
    al.changed_fields
FROM audit_logs al
WHERE al.created_at > NOW() - INTERVAL '24 hours'
ORDER BY al.created_at DESC;

-- User activity summary
CREATE OR REPLACE VIEW user_activity_summary AS
SELECT
    user_id,
    user_email,
    COUNT(*) as total_actions,
    COUNT(*) FILTER (WHERE action = 'CREATE') as creates,
    COUNT(*) FILTER (WHERE action = 'READ') as reads,
    COUNT(*) FILTER (WHERE action = 'UPDATE') as updates,
    COUNT(*) FILTER (WHERE action = 'DELETE') as deletes,
    COUNT(*) FILTER (WHERE action = 'SEARCH') as searches,
    MIN(created_at) as first_activity,
    MAX(created_at) as last_activity
FROM audit_logs
GROUP BY user_id, user_email;

-- Suspicious activity view (potential security issues)
CREATE OR REPLACE VIEW suspicious_activity AS
SELECT
    al.*
FROM audit_logs al
WHERE
    -- Multiple failed actions
    al.response_status >= 400
    -- Or actions on resources not owned
    OR al.description LIKE '%Access denied%'
    -- Or unusual number of deletes
    OR al.action = 'DELETE'
ORDER BY al.created_at DESC
LIMIT 100;

-- =============================================
-- Statistics Functions
-- =============================================

-- Get activity count by action type for a date range
CREATE OR REPLACE FUNCTION get_activity_stats(
    p_start_date TIMESTAMP WITH TIME ZONE DEFAULT NOW() - INTERVAL '7 days',
    p_end_date TIMESTAMP WITH TIME ZONE DEFAULT NOW()
)
RETURNS TABLE (
    action VARCHAR(50),
    count BIGINT
) AS $$
BEGIN
    RETURN QUERY
    SELECT al.action, COUNT(*)::BIGINT
    FROM audit_logs al
    WHERE al.created_at BETWEEN p_start_date AND p_end_date
    GROUP BY al.action
    ORDER BY COUNT(*) DESC;
END;
$$ LANGUAGE plpgsql;

-- Get most active users
CREATE OR REPLACE FUNCTION get_most_active_users(
    p_limit INT DEFAULT 10,
    p_days INT DEFAULT 7
)
RETURNS TABLE (
    user_id INT,
    user_email VARCHAR(255),
    action_count BIGINT
) AS $$
BEGIN
    RETURN QUERY
    SELECT al.user_id, al.user_email, COUNT(*)::BIGINT as action_count
    FROM audit_logs al
    WHERE al.created_at > NOW() - (p_days || ' days')::INTERVAL
    GROUP BY al.user_id, al.user_email
    ORDER BY action_count DESC
    LIMIT p_limit;
END;
$$ LANGUAGE plpgsql;

-- =============================================
-- Comments
-- =============================================
COMMENT ON TABLE audit_logs IS 'Comprehensive audit trail for all system activities';
COMMENT ON COLUMN audit_logs.action IS 'Type of action: CREATE, READ, UPDATE, DELETE, SEARCH, LOGIN, LOGOUT, EXPORT';
COMMENT ON COLUMN audit_logs.old_values IS 'JSON snapshot of record before change (for UPDATE/DELETE)';
COMMENT ON COLUMN audit_logs.new_values IS 'JSON snapshot of record after change (for CREATE/UPDATE)';

-- Verify creation
SELECT 'Audit logging system created successfully' as status;
