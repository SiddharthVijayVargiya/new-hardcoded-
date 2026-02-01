-- =============================================
-- Multi-Tenant Migration Script
-- Adds owner_id to clients table for data isolation
-- =============================================

-- Step 1: Add owner_id column to clients table
ALTER TABLE clients
ADD COLUMN IF NOT EXISTS owner_id INT REFERENCES users(id) ON DELETE SET NULL;

-- Step 2: Create index for faster queries
CREATE INDEX IF NOT EXISTS idx_clients_owner ON clients (owner_id);

-- Step 3: Assign existing clients to admin user (id=1) for now
-- In production, you'd map these properly
UPDATE clients SET owner_id = 1 WHERE owner_id IS NULL;

-- Step 4: Create a view for easy tenant-filtered queries
CREATE OR REPLACE VIEW client_tenant_view AS
SELECT
    c.*,
    u.email as owner_email,
    u.full_name as owner_name
FROM clients c
LEFT JOIN users u ON c.owner_id = u.id;

-- Step 5: Function to get clients for a specific user (with admin check)
CREATE OR REPLACE FUNCTION get_user_clients(
    p_user_id INT,
    p_user_role VARCHAR
)
RETURNS SETOF clients AS $$
BEGIN
    IF p_user_role = 'admin' THEN
        -- Admin sees all clients
        RETURN QUERY SELECT * FROM clients ORDER BY name;
    ELSE
        -- Regular users see only their clients
        RETURN QUERY SELECT * FROM clients WHERE owner_id = p_user_id ORDER BY name;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- Step 6: Function to check if user can access a specific client
CREATE OR REPLACE FUNCTION can_access_client(
    p_client_id INT,
    p_user_id INT,
    p_user_role VARCHAR
)
RETURNS BOOLEAN AS $$
DECLARE
    v_owner_id INT;
BEGIN
    -- Admin can access any client
    IF p_user_role = 'admin' THEN
        RETURN TRUE;
    END IF;

    -- Check if user owns this client
    SELECT owner_id INTO v_owner_id FROM clients WHERE id = p_client_id;

    RETURN v_owner_id = p_user_id;
END;
$$ LANGUAGE plpgsql;

-- Step 7: Add comments for documentation
COMMENT ON COLUMN clients.owner_id IS 'User ID who owns this client record (for multi-tenancy)';

-- Verify the migration
SELECT
    'Migration Complete' as status,
    COUNT(*) as total_clients,
    COUNT(DISTINCT owner_id) as unique_owners
FROM clients;
