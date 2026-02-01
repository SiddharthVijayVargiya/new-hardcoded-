-- RAG System Schema for Multi-Tenant Agentic System
-- Run this after enabling pgvector extension

-- Enable pgvector extension (run as superuser if needed)
CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================
-- DOCUMENT STORAGE
-- ============================================

-- Document store for RAG (tenant-isolated)
CREATE TABLE IF NOT EXISTS documents (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    title VARCHAR(500),
    content TEXT NOT NULL,
    doc_type VARCHAR(50) DEFAULT 'knowledge', -- 'knowledge', 'policy', 'faq', 'product'
    metadata JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Index for tenant isolation
CREATE INDEX IF NOT EXISTS idx_documents_tenant ON documents(tenant_id);
CREATE INDEX IF NOT EXISTS idx_documents_type ON documents(doc_type);

-- ============================================
-- VECTOR EMBEDDINGS
-- ============================================

-- Vector embeddings table (768 dimensions for Gemini embedding-001)
CREATE TABLE IF NOT EXISTS document_embeddings (
    id SERIAL PRIMARY KEY,
    document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    tenant_id INTEGER NOT NULL,
    chunk_text TEXT NOT NULL,
    chunk_index INTEGER DEFAULT 0,
    embedding vector(3072),
    created_at TIMESTAMP DEFAULT NOW()
);

-- Index for fast similarity search
CREATE INDEX IF NOT EXISTS idx_embeddings_vector ON document_embeddings
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

-- Index for tenant filtering
CREATE INDEX IF NOT EXISTS idx_embeddings_tenant ON document_embeddings(tenant_id);

-- ============================================
-- QUERY LOGGING & ANALYTICS
-- ============================================

-- Query logs for analytics and debugging
CREATE TABLE IF NOT EXISTS query_logs (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    user_id INTEGER,
    query_text TEXT NOT NULL,
    query_type VARCHAR(20), -- 'deterministic', 'probabilistic', 'hybrid'
    classified_intent VARCHAR(100),
    response_text TEXT,
    sources JSONB DEFAULT '[]',
    latency_ms INTEGER,
    success BOOLEAN DEFAULT true,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_query_logs_tenant ON query_logs(tenant_id);
CREATE INDEX IF NOT EXISTS idx_query_logs_created ON query_logs(created_at DESC);

-- ============================================
-- N8N WORKFLOW REGISTRY
-- ============================================

-- Registry of available N8N workflows as tools
CREATE TABLE IF NOT EXISTS n8n_workflows (
    id SERIAL PRIMARY KEY,
    workflow_name VARCHAR(100) UNIQUE NOT NULL,
    webhook_url VARCHAR(500) NOT NULL,
    description TEXT,
    intent_keywords TEXT[], -- Keywords that trigger this workflow
    required_params JSONB DEFAULT '[]',
    sample_queries TEXT[], -- Example queries that map to this workflow
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Insert default workflows for Client Management System
INSERT INTO n8n_workflows (workflow_name, webhook_url, description, intent_keywords, required_params, sample_queries) VALUES
(
    'get_client_by_id',
    'http://localhost:5678/webhook/get-client',
    'Fetch client details by their ID',
    ARRAY['client', 'details', 'information', 'profile', 'id'],
    '["client_id"]',
    ARRAY['Show client 123', 'Get details of client ID 5', 'Client information for ID 10']
),
(
    'search_clients',
    'http://localhost:5678/webhook/search-clients',
    'Search clients by name, mobile, PAN, or Aadhaar',
    ARRAY['search', 'find', 'lookup', 'name', 'mobile', 'pan', 'aadhaar'],
    '["search_term"]',
    ARRAY['Find client named Rajesh', 'Search for PAN ABCDE1234F', 'Look up mobile 9876543210']
),
(
    'get_recent_clients',
    'http://localhost:5678/webhook/recent-clients',
    'Get most recently added clients',
    ARRAY['recent', 'latest', 'new', 'last'],
    '["limit"]',
    ARRAY['Show my recent clients', 'List last 10 clients', 'New clients added']
),
(
    'get_client_stats',
    'http://localhost:5678/webhook/client-stats',
    'Get overall statistics - total clients, SIP amounts, etc.',
    ARRAY['stats', 'statistics', 'summary', 'overview', 'total', 'count', 'how many'],
    '[]',
    ARRAY['How many clients do I have?', 'Show my statistics', 'Client summary', 'Total SIP amount']
),
(
    'get_sip_summary',
    'http://localhost:5678/webhook/sip-summary',
    'Get SIP investment summary and breakdown',
    ARRAY['sip', 'investment', 'mutual fund', 'mf'],
    '[]',
    ARRAY['Show SIP summary', 'My SIP investments', 'Mutual fund overview']
),
(
    'get_clients_by_status',
    'http://localhost:5678/webhook/clients-by-status',
    'Filter clients by SIP status, ITR status, or GST status',
    ARRAY['active', 'inactive', 'pending', 'status', 'filed', 'registered'],
    '["status_type", "status_value"]',
    ARRAY['Show active SIP clients', 'Clients with pending ITR', 'List GST registered clients']
)
ON CONFLICT (workflow_name) DO NOTHING;

-- ============================================
-- CHAT HISTORY
-- ============================================

-- Store chat conversations
CREATE TABLE IF NOT EXISTS chat_sessions (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    title VARCHAR(200),
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL, -- 'user' or 'assistant'
    content TEXT NOT NULL,
    query_type VARCHAR(20), -- For assistant messages
    sources JSONB DEFAULT '[]',
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_tenant ON chat_sessions(tenant_id);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_user ON chat_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id);

-- ============================================
-- SAMPLE KNOWLEDGE BASE DOCUMENTS
-- ============================================

-- Insert sample documents for RAG (Financial Advisor knowledge base)
INSERT INTO documents (tenant_id, title, content, doc_type) VALUES
(1, 'KYC Requirements',
'Know Your Customer (KYC) Requirements for Mutual Fund Investments:

1. Identity Proof (any one):
   - PAN Card (mandatory for investments above Rs. 50,000)
   - Aadhaar Card
   - Passport
   - Voter ID
   - Driving License

2. Address Proof (any one):
   - Aadhaar Card
   - Passport
   - Utility Bills (not older than 3 months)
   - Bank Statement (not older than 3 months)

3. Photograph:
   - Recent passport-size photograph

4. For NRIs:
   - Copy of Passport
   - Overseas Address Proof
   - PIO/OCI Card (if applicable)

KYC can be done online through:
- CAMS KRA
- KARVY KRA
- CVL KRA

Once KYC is completed with one mutual fund, it is valid for all AMCs.', 'policy'),

(1, 'SIP Cancellation Process',
'SIP (Systematic Investment Plan) Cancellation Process:

1. Online Cancellation:
   - Log in to the AMC website or app
   - Go to SIP Management section
   - Select the SIP to cancel
   - Submit cancellation request
   - Cancellation effective from next installment

2. Offline Cancellation:
   - Download SIP cancellation form from AMC website
   - Fill in folio number, SIP details
   - Submit to AMC office or registrar (CAMS/Karvy)
   - Keep acknowledgment copy

3. Important Points:
   - Cancel at least 15 days before next SIP date
   - No exit load on cancellation (only on redemption)
   - Existing units remain invested
   - Can restart SIP anytime with new registration

4. Through Distributor:
   - Contact your financial advisor
   - They can process cancellation on your behalf
   - Faster processing through distributor portal', 'process'),

(1, 'ELSS Tax Benefits',
'ELSS (Equity Linked Savings Scheme) Tax Benefits:

1. Section 80C Deduction:
   - Maximum deduction: Rs. 1,50,000 per year
   - Reduces taxable income
   - Available for individuals and HUFs

2. Lock-in Period:
   - Shortest among 80C investments (3 years)
   - Compare: PPF (15 years), NSC (5 years), Tax FD (5 years)

3. Tax on Returns:
   - LTCG above Rs. 1 lakh taxed at 10%
   - No indexation benefit
   - Dividends taxable as per slab

4. Benefits:
   - Potential for higher returns (equity exposure)
   - Professional fund management
   - SIP option available (each SIP has 3-year lock-in)
   - No TDS on redemption

5. Example Calculation:
   If in 30% tax bracket and invest Rs. 1,50,000:
   Tax saved = 1,50,000 × 30% = Rs. 45,000
   Plus potential capital appreciation', 'knowledge'),

(1, 'Client Complaint Handling',
'Client Complaint Handling Process:

1. Receiving Complaints:
   - Listen actively without interrupting
   - Document all details accurately
   - Acknowledge receipt within 24 hours

2. Categories:
   - Service delays
   - Transaction errors
   - Statement discrepancies
   - NAV related issues
   - Redemption delays

3. Resolution Timeline:
   - Acknowledgment: Within 24 hours
   - Initial response: Within 3 working days
   - Resolution: Within 15 working days
   - Escalation if unresolved: Within 30 days

4. Escalation Matrix:
   Level 1: Relationship Manager
   Level 2: Branch Manager
   Level 3: Customer Service Head
   Level 4: SEBI SCORES portal

5. Documentation:
   - Maintain complaint register
   - Track TAT (Turn Around Time)
   - Monthly MIS reporting
   - Root cause analysis for recurring issues

6. SEBI SCORES:
   - Online complaint portal: scores.gov.in
   - For unresolved complaints after 30 days
   - AMC must respond within 30 days on SCORES', 'process'),

(1, 'Nomination Process for Mutual Funds',
'Nomination Process for Mutual Fund Investments:

1. What is Nomination:
   - Designating a person to receive MF units in case of investor death
   - Up to 3 nominees allowed
   - Percentage allocation must total 100%

2. Who Can Nominate:
   - Individual investors (single or joint)
   - Not available for: POA holders, NRIs (some restrictions)

3. How to Add Nomination:
   Online:
   - Log in to AMC portal
   - Go to Profile/Nomination section
   - Add nominee details with Aadhaar/PAN
   - E-sign or physical form submission

   Offline:
   - Fill Form SH-13 (Nomination form)
   - Submit to AMC/RTA with investor signature
   - Witness signature required

4. Nominee Details Required:
   - Full name
   - Relationship
   - Date of birth
   - Address
   - PAN/Aadhaar (for claims)
   - Allocation percentage

5. Claiming Process (for nominees):
   - Death certificate (original + copy)
   - Nominee KYC documents
   - Transmission request form
   - Bank account details for redemption

6. Important Notes:
   - Nomination can be changed anytime
   - Joint holders: Nomination invalid if surviving holder exists
   - Minor nominee: Guardian details required', 'process')

ON CONFLICT DO NOTHING;

-- ============================================
-- HELPER FUNCTIONS
-- ============================================

-- Function to search similar documents
CREATE OR REPLACE FUNCTION search_similar_documents(
    query_embedding vector(3072),
    p_tenant_id INTEGER,
    p_limit INTEGER DEFAULT 5
)
RETURNS TABLE (
    document_id INTEGER,
    chunk_text TEXT,
    similarity FLOAT
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        de.document_id,
        de.chunk_text,
        1 - (de.embedding <=> query_embedding) as similarity
    FROM document_embeddings de
    WHERE de.tenant_id = p_tenant_id
    ORDER BY de.embedding <=> query_embedding
    LIMIT p_limit;
END;
$$ LANGUAGE plpgsql;

-- ============================================
-- ROW LEVEL SECURITY (Optional - for extra safety)
-- ============================================

-- Uncomment if you want RLS enabled
-- ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE document_embeddings ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE query_logs ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE chat_sessions ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE documents IS 'Stores knowledge base documents for RAG system';
COMMENT ON TABLE document_embeddings IS 'Stores vector embeddings of document chunks';
COMMENT ON TABLE n8n_workflows IS 'Registry of N8N workflows available as tools';
COMMENT ON TABLE query_logs IS 'Logs all queries for analytics and debugging';
