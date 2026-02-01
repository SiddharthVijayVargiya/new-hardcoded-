-- =============================================
-- Client Management System - PostgreSQL Schema
-- =============================================

-- Drop table if exists (for fresh setup)
DROP TABLE IF EXISTS clients CASCADE;

-- Create clients table
CREATE TABLE clients (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    mobile VARCHAR(15),
    email VARCHAR(255),
    aadhaar_number VARCHAR(12),
    pan_number VARCHAR(10),
    gst_number VARCHAR(15),
    bank_name VARCHAR(100),
    account_number VARCHAR(20),
    ifsc_code VARCHAR(11),
    sip_status VARCHAR(20) DEFAULT 'inactive', -- active, inactive, paused
    sip_amount DECIMAL(12, 2) DEFAULT 0,
    mutual_funds JSONB DEFAULT '[]'::jsonb,
    gst_status VARCHAR(20) DEFAULT 'not_registered', -- registered, not_registered, cancelled
    itr_status VARCHAR(20) DEFAULT 'pending', -- filed, pending, not_required
    life_insurance JSONB DEFAULT '[]'::jsonb,
    health_insurance JSONB DEFAULT '[]'::jsonb,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- =============================================
-- Indexes for faster searches
-- =============================================

-- Index on name for partial text search (case-insensitive)
CREATE INDEX idx_clients_name_lower ON clients (LOWER(name));
CREATE INDEX idx_clients_name_trgm ON clients USING gin (name gin_trgm_ops);

-- Indexes on exact match fields
CREATE INDEX idx_clients_mobile ON clients (mobile);
CREATE INDEX idx_clients_aadhaar ON clients (aadhaar_number);
CREATE INDEX idx_clients_pan ON clients (pan_number);
CREATE INDEX idx_clients_gst ON clients (gst_number);
CREATE INDEX idx_clients_account ON clients (account_number);

-- Index on email
CREATE INDEX idx_clients_email ON clients (email);

-- Composite index for common search combinations
CREATE INDEX idx_clients_name_mobile ON clients (name, mobile);

-- =============================================
-- Enable trigram extension for fuzzy search
-- =============================================
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- =============================================
-- Function to auto-update updated_at timestamp
-- =============================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Trigger to auto-update updated_at
CREATE TRIGGER update_clients_updated_at
    BEFORE UPDATE ON clients
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- =============================================
-- Sample Data (10 dummy clients)
-- =============================================

INSERT INTO clients (name, mobile, email, aadhaar_number, pan_number, gst_number, bank_name, account_number, ifsc_code, sip_status, sip_amount, mutual_funds, gst_status, itr_status, life_insurance, health_insurance, notes) VALUES

-- Client 1
('Rajesh Kumar Sharma', '9876543210', 'rajesh.sharma@email.com', '123456789012', 'ABCDE1234F', '27ABCDE1234F1Z5', 'State Bank of India', '10234567890', 'SBIN0001234', 'active', 5000.00,
'[{"fund_name": "SBI Bluechip Fund", "amount": 50000, "units": 1250.50}, {"fund_name": "HDFC Mid-Cap Fund", "amount": 30000, "units": 890.25}]',
'registered', 'filed',
'[{"policy_number": "LI123456", "provider": "LIC", "sum_assured": 2500000, "premium": 25000}]',
'[{"policy_number": "HI789012", "provider": "Star Health", "sum_assured": 500000, "premium": 15000}]',
'Long-term client, prefers equity funds'),

-- Client 2
('Priya Patel', '8765432109', 'priya.patel@gmail.com', '234567890123', 'PQRST5678G', NULL, 'HDFC Bank', '20345678901', 'HDFC0002345', 'active', 10000.00,
'[{"fund_name": "Axis Long Term Equity", "amount": 100000, "units": 2500.00}]',
'not_registered', 'filed',
'[{"policy_number": "LI234567", "provider": "ICICI Prudential", "sum_assured": 5000000, "premium": 45000}]',
'[{"policy_number": "HI890123", "provider": "HDFC Ergo", "sum_assured": 1000000, "premium": 22000}]',
'Interested in tax-saving investments'),

-- Client 3
('Amit Singh Verma', '7654321098', 'amit.verma@company.com', '345678901234', 'LMNOP9012H', '29LMNOP9012H1Z8', 'ICICI Bank', '30456789012', 'ICIC0003456', 'paused', 7500.00,
'[{"fund_name": "Kotak Standard Multicap", "amount": 75000, "units": 1800.75}]',
'registered', 'pending',
'[]',
'[{"policy_number": "HI901234", "provider": "Max Bupa", "sum_assured": 750000, "premium": 18000}]',
'GST filing due next month'),

-- Client 4
('Sunita Devi Agarwal', '6543210987', 'sunita.agarwal@yahoo.com', '456789012345', 'WXYZ3456I', NULL, 'Axis Bank', '40567890123', 'UTIB0004567', 'inactive', 0,
'[]',
'not_registered', 'not_required',
'[{"policy_number": "LI345678", "provider": "SBI Life", "sum_assured": 1000000, "premium": 12000}]',
'[]',
'Housewife, husband handles investments'),

-- Client 5
('Mohammed Farhan Khan', '9988776655', 'farhan.khan@business.com', '567890123456', 'JKLMN7890J', '07JKLMN7890J1Z2', 'Kotak Mahindra Bank', '50678901234', 'KKBK0005678', 'active', 25000.00,
'[{"fund_name": "Mirae Asset Large Cap", "amount": 200000, "units": 4500.00}, {"fund_name": "Parag Parikh Flexi Cap", "amount": 150000, "units": 3200.50}, {"fund_name": "UTI Nifty Index Fund", "amount": 100000, "units": 2800.00}]',
'registered', 'filed',
'[{"policy_number": "LI456789", "provider": "Max Life", "sum_assured": 10000000, "premium": 85000}, {"policy_number": "LI456790", "provider": "HDFC Life", "sum_assured": 5000000, "premium": 42000}]',
'[{"policy_number": "HI012345", "provider": "Care Health", "sum_assured": 2000000, "premium": 35000}]',
'High net worth client, multiple businesses'),

-- Client 6
('Ananya Krishnamurthy', '8877665544', 'ananya.k@techfirm.com', '678901234567', 'DEFGH2345K', NULL, 'Yes Bank', '60789012345', 'YESB0006789', 'active', 15000.00,
'[{"fund_name": "Nippon India Small Cap", "amount": 80000, "units": 2100.25}]',
'not_registered', 'filed',
'[]',
'[{"policy_number": "HI123456", "provider": "Niva Bupa", "sum_assured": 500000, "premium": 12000}]',
'IT professional, interested in aggressive growth funds'),

-- Client 7
('Vikram Reddy Gundlapalli', '7766554433', 'vikram.reddy@gmail.com', '789012345678', 'STUVW6789L', '36STUVW6789L1Z4', 'Bank of Baroda', '70890123456', 'BARB0007890', 'active', 8000.00,
'[{"fund_name": "ICICI Pru Balanced Advantage", "amount": 120000, "units": 3000.00}]',
'registered', 'filed',
'[{"policy_number": "LI567890", "provider": "Bajaj Allianz", "sum_assured": 3000000, "premium": 28000}]',
'[{"policy_number": "HI234567", "provider": "Bajaj Allianz Health", "sum_assured": 1000000, "premium": 25000}]',
'Government employee, conservative investor'),

-- Client 8
('Deepa Nair Menon', '6655443322', 'deepa.menon@startup.io', '890123456789', 'GHIJK0123M', NULL, 'IndusInd Bank', '80901234567', 'INDB0008901', 'inactive', 0,
'[{"fund_name": "DSP Tax Saver", "amount": 50000, "units": 1100.50}]',
'not_registered', 'pending',
'[]',
'[]',
'Startup founder, irregular income'),

-- Client 9
('Sanjay Gupta', '9123456780', 'sanjay.gupta@manufacturing.com', '901234567890', 'NOPQR4567N', '09NOPQR4567N1Z6', 'Punjab National Bank', '90012345678', 'PUNB0009012', 'active', 20000.00,
'[{"fund_name": "Tata Digital India", "amount": 60000, "units": 1500.75}, {"fund_name": "HDFC Flexi Cap", "amount": 90000, "units": 2200.00}]',
'registered', 'filed',
'[{"policy_number": "LI678901", "provider": "Tata AIA", "sum_assured": 7500000, "premium": 65000}]',
'[{"policy_number": "HI345678", "provider": "Star Health", "sum_assured": 1500000, "premium": 28000}]',
'Manufacturing business owner, quarterly GST filer'),

-- Client 10
('Kavitha Subramanian', '8234567891', 'kavitha.s@education.org', '012345678901', 'UVWXY8901O', NULL, 'Canara Bank', '01234567890', 'CNRB0010123', 'paused', 3000.00,
'[{"fund_name": "Franklin India Prima Fund", "amount": 40000, "units": 950.25}]',
'not_registered', 'filed',
'[{"policy_number": "LI789012", "provider": "LIC", "sum_assured": 1500000, "premium": 18000}]',
'[{"policy_number": "HI456789", "provider": "HDFC Ergo", "sum_assured": 300000, "premium": 8000}]',
'School teacher, conservative investor, SIP paused due to personal reasons'),

-- Client 11 (Bonus)
('Arjun Malhotra', '9345678902', 'arjun.malhotra@consulting.com', '112233445566', 'CDEFG1234P', '06CDEFG1234P1Z9', 'Standard Chartered', '11223344556', 'SCBL0011234', 'active', 50000.00,
'[{"fund_name": "Motilal Oswal Nasdaq 100", "amount": 300000, "units": 5500.00}, {"fund_name": "PGIM India Midcap", "amount": 200000, "units": 4200.75}, {"fund_name": "Quant Active Fund", "amount": 150000, "units": 3100.50}]',
'registered', 'filed',
'[{"policy_number": "LI890123", "provider": "HDFC Life", "sum_assured": 15000000, "premium": 120000}]',
'[{"policy_number": "HI567890", "provider": "Care Health", "sum_assured": 5000000, "premium": 75000}]',
'Management consultant, very high net worth, aggressive investor'),

-- Client 12 (Bonus)
('Meera Joshi', '8456789013', 'meera.joshi@freelance.com', '223344556677', 'HIJKL5678Q', NULL, 'Federal Bank', '22334455667', 'FDRL0012345', 'active', 6000.00,
'[{"fund_name": "Canara Robeco Emerging Equities", "amount": 45000, "units": 1050.00}]',
'not_registered', 'pending',
'[]',
'[{"policy_number": "HI678901", "provider": "Manipal Cigna", "sum_assured": 400000, "premium": 10000}]',
'Freelance designer, needs to file ITR');

-- =============================================
-- Verify data insertion
-- =============================================
SELECT COUNT(*) as total_clients FROM clients;
