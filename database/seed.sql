INSERT INTO users (
    id, email, password_hash, full_name, role, badge_number, agency
) VALUES
    (
        'user-admin-001',
        CASE
            WHEN EXISTS (SELECT 1 FROM users WHERE email = 'admin@crimelens.ai' AND id <> 'user-admin-001')
            THEN 'seed-admin@crimelens.ai'
            ELSE 'admin@crimelens.ai'
        END,
        crypt('AdminSecret123!', gen_salt('bf')),
        'CrimeLens Administrator',
        'ADMIN',
        'ADMIN-001',
        'CrimeLens Command Centre'
    ),
    (
        'user-inv-002',
        'investigator@crimelens.ai',
        crypt('Investigator123!', gen_salt('bf')),
        'Demo Investigator',
        'INVESTIGATOR',
        'INV-002',
        'State Investigation Unit'
    ),
    (
        'user-analyst-003',
        'analyst@crimelens.ai',
        crypt('Analyst123!', gen_salt('bf')),
        'Network Analyst',
        'ANALYST',
        'ANL-003',
        'Financial Intelligence Cell'
    )
ON CONFLICT (id) DO NOTHING;

CREATE TEMP TABLE fir_seed (
    case_id TEXT,
    complaint TEXT,
    persons TEXT,
    phone TEXT,
    vehicle TEXT,
    upi_id TEXT,
    location TEXT,
    incident_date DATE
);

\copy fir_seed FROM '/datasets/fir/fir_cases.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

INSERT INTO cases (
    id, case_number, title, description, complaint, status, priority,
    owner_id, assigned_investigator_ids, tags, location, incident_date
)
SELECT
    case_id,
    case_id,
    'Synthetic investigation ' || case_id,
    left(complaint, 2000),
    complaint,
    CASE WHEN right(case_id, 1)::integer % 4 = 0 THEN 'IN_PROGRESS' ELSE 'OPEN' END,
    CASE
        WHEN right(case_id, 2)::integer % 11 = 0 THEN 'CRITICAL'
        WHEN right(case_id, 2)::integer % 5 = 0 THEN 'HIGH'
        ELSE 'MEDIUM'
    END,
    'user-admin-001',
    '["user-admin-001","user-inv-002"]'::jsonb,
    jsonb_build_array('synthetic', lower(split_part(location, ' ', 1))),
    location,
    incident_date
FROM fir_seed
ON CONFLICT (id) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT
    'ent-' || md5(case_id || ':PERSON:' || lower(trim(person))),
    case_id,
    trim(person),
    lower(trim(person)),
    'PERSON',
    'Named in FIR complaint',
    0.90
FROM fir_seed
CROSS JOIN LATERAL unnest(string_to_array(persons, '|')) AS person
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT 'ent-' || md5(case_id || ':PHONE:' || regexp_replace(phone, '\D', '', 'g')),
       case_id, phone, regexp_replace(phone, '\D', '', 'g'), 'PHONE_NUMBER',
       'Phone observed in FIR complaint', 0.99
FROM fir_seed
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT 'ent-' || md5(case_id || ':VEHICLE:' || upper(regexp_replace(vehicle, '[^A-Za-z0-9]', '', 'g'))),
       case_id, vehicle, upper(regexp_replace(vehicle, '[^A-Za-z0-9]', '', 'g')), 'VEHICLE',
       'Vehicle observed in FIR complaint', 0.98
FROM fir_seed
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT 'ent-' || md5(case_id || ':UPI:' || lower(upi_id)),
       case_id, upi_id, lower(upi_id), 'UPI_ID',
       'UPI identifier observed in FIR complaint', 0.99
FROM fir_seed
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT 'ent-' || md5(case_id || ':LOCATION:' || lower(location)),
       case_id, location, lower(location), 'LOCATION',
       'Location observed in FIR complaint', 0.90
FROM fir_seed
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT 'ent-' || md5(case_id || ':BANK_ACCOUNT:' || account_number),
       case_id, account_number, account_number, 'BANK_ACCOUNT',
       'Bank account observed in FIR complaint', 0.96
FROM (
    SELECT case_id, substring(complaint FROM 'bank account number ([0-9]{9,18})') AS account_number
    FROM fir_seed
) extracted
WHERE account_number IS NOT NULL
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT 'ent-' || md5(case_id || ':AADHAAR:' || aadhaar_number),
       case_id, aadhaar_number, aadhaar_number, 'AADHAAR',
       'Synthetic Aadhaar-format identifier observed in FIR complaint', 0.97
FROM (
    SELECT case_id,
           regexp_replace(substring(complaint FROM 'Aadhaar ([0-9 ]{14})'), '\D', '', 'g') AS aadhaar_number
    FROM fir_seed
) extracted
WHERE length(aadhaar_number) = 12
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT 'ent-' || md5(case_id || ':PAN:' || pan_number),
       case_id, pan_number, pan_number, 'PAN',
       'Synthetic PAN-format identifier observed in FIR complaint', 0.98
FROM (
    SELECT case_id, upper(substring(complaint FROM 'PAN ([A-Za-z]{5}[0-9]{4}[A-Za-z])')) AS pan_number
    FROM fir_seed
) extracted
WHERE pan_number IS NOT NULL
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

CREATE TEMP TABLE cdr_seed (
    cdr_id TEXT,
    case_id TEXT,
    caller TEXT,
    receiver TEXT,
    occurred_at TIMESTAMPTZ,
    duration_seconds INTEGER,
    tower TEXT,
    imei TEXT
);

\copy cdr_seed FROM '/datasets/cdr/cdr.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

INSERT INTO cdr_records
SELECT * FROM cdr_seed
ON CONFLICT (case_id, cdr_id) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT DISTINCT
    'ent-' || md5(case_id || ':PHONE:' || regexp_replace(phone, '\D', '', 'g')),
    case_id,
    phone,
    regexp_replace(phone, '\D', '', 'g'),
    'PHONE_NUMBER',
    'Phone observed in call detail records',
    1.0
FROM (
    SELECT case_id, caller AS phone FROM cdr_seed
    UNION
    SELECT case_id, receiver AS phone FROM cdr_seed
) phones
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO relationships (
    id, case_id, source_entity_id, target_entity_id, relationship_type,
    description, properties, confidence_score
)
SELECT
    'rel-' || md5(cdr_id),
    case_id,
    'ent-' || md5(case_id || ':PHONE:' || regexp_replace(caller, '\D', '', 'g')),
    'ent-' || md5(case_id || ':PHONE:' || regexp_replace(receiver, '\D', '', 'g')),
    'CALLED',
    'Synthetic call detail record',
    jsonb_build_object(
        'cdr_id', cdr_id,
        'timestamp', occurred_at,
        'duration_seconds', duration_seconds,
        'tower', tower,
        'imei', imei
    ),
    1.0
FROM cdr_seed
ON CONFLICT (id) DO NOTHING;

CREATE TEMP TABLE transaction_seed (
    sender TEXT,
    receiver TEXT,
    amount NUMERIC(14,2),
    upi_id TEXT,
    occurred_at TIMESTAMPTZ,
    transaction_id TEXT,
    case_id TEXT
);

\copy transaction_seed FROM '/datasets/transactions/transactions.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

INSERT INTO transactions
SELECT transaction_id, case_id, sender, receiver, amount, upi_id, occurred_at
FROM transaction_seed
ON CONFLICT (case_id, transaction_id) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT DISTINCT
    'ent-' || md5(case_id || ':BANK_ACCOUNT:' || account_number),
    case_id,
    account_number,
    account_number,
    'BANK_ACCOUNT',
    'Account observed in transaction records',
    1.0
FROM (
    SELECT case_id, sender AS account_number FROM transaction_seed
    UNION
    SELECT case_id, receiver AS account_number FROM transaction_seed
) accounts
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, confidence_score)
SELECT DISTINCT
    'ent-' || md5(case_id || ':UPI:' || lower(upi_id)),
    case_id,
    upi_id,
    lower(upi_id),
    'UPI_ID',
    'UPI identifier observed in transaction records',
    1.0
FROM transaction_seed
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO relationships (
    id, case_id, source_entity_id, target_entity_id, relationship_type,
    description, properties, confidence_score
)
SELECT
    'rel-' || md5(transaction_id),
    case_id,
    'ent-' || md5(case_id || ':BANK_ACCOUNT:' || sender),
    'ent-' || md5(case_id || ':BANK_ACCOUNT:' || receiver),
    'TRANSFERRED_TO',
    'Synthetic financial transaction',
    jsonb_build_object(
        'transaction_id', transaction_id,
        'timestamp', occurred_at,
        'amount', amount,
        'upi_id', upi_id
    ),
    1.0
FROM transaction_seed
ON CONFLICT (id) DO NOTHING;

UPDATE cases c
SET entity_count = counts.entity_count,
    relationship_count = counts.relationship_count,
    updated_at = NOW()
FROM (
    SELECT
        c2.id,
        count(DISTINCT e.id)::integer AS entity_count,
        count(DISTINCT r.id)::integer AS relationship_count
    FROM cases c2
    LEFT JOIN entities e ON e.case_id = c2.id
    LEFT JOIN relationships r ON r.case_id = c2.id
    GROUP BY c2.id
) counts
WHERE c.id = counts.id;

-- Demo presentation cases (DEMO-FIR-001..005) with full 8-source coverage on DEMO-FIR-001 (Suresh Sharma)
INSERT INTO cases (id, case_number, title, description, complaint, status, priority, owner_id, assigned_investigator_ids, tags, location)
VALUES
    ('DEMO-FIR-001', 'DEMO-FIR-001', 'Courier Phishing Network - Lucknow',
     'Complainant received fake courier SMS demanding KYC update. Paid fee via demohub26189@upi. Suspect Suresh Sharma used phone 9000990189 and fled in vehicle UP 32 AB 2618.',
     'Complainant received fake courier SMS demanding KYC update. Paid fee via demohub26189@upi. Suspect Suresh Sharma used phone 9000990189 and fled in vehicle UP 32 AB 2618.',
     'OPEN', 'HIGH', 'user-admin-001', '["user-admin-001","user-inv-002"]'::jsonb, '["phishing","DEMO","Lucknow"]'::jsonb, 'Lucknow'),
    ('DEMO-FIR-002', 'DEMO-FIR-002', 'Online Marketplace Fraud - Kanpur',
     'Victim defrauded during used electronics purchase. Suspect Priya Verma demanded payment to demohub26189@upi and called from 9000990189. Vehicle UP 32 AB 2618.',
     'Victim defrauded during used electronics purchase. Suspect Priya Verma demanded payment to demohub26189@upi and called from 9000990189. Vehicle UP 32 AB 2618.',
     'IN_PROGRESS', 'HIGH', 'user-admin-001', '["user-admin-001","user-inv-002"]'::jsonb, '["marketplace_fraud","DEMO","Kanpur"]'::jsonb, 'Kanpur'),
    ('DEMO-FIR-003', 'DEMO-FIR-003', 'Mule Account Operation - Hyderabad',
     'Suspect Rajesh Gupta operating financial transfers via mule26189@ybl into account 123456789012 under North Star Trading. Phone 9876502618.',
     'Suspect Rajesh Gupta operating financial transfers via mule26189@ybl into account 123456789012 under North Star Trading. Phone 9876502618.',
     'OPEN', 'HIGH', 'user-admin-001', '["user-admin-001","user-inv-002"]'::jsonb, '["mule_account","DEMO","Hyderabad"]'::jsonb, 'Hyderabad')
ON CONFLICT (id) DO NOTHING;

INSERT INTO entities (id, case_id, name, normalized_value, entity_type, description, properties, confidence_score, review_status)
VALUES
    ('ent-DEMO-FIR-001-suresh_sharma', 'DEMO-FIR-001', 'Suresh Sharma', 'suresh sharma', 'PERSON', 'Primary suspect across FIR, CDR, surveillance, social media, criminal history, and intelligence', '{"occurrences":[{"document_id":"demo-fir","source_field":"fir_text","start_offset":104,"end_offset":117}]}'::jsonb, 0.98, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-phone-9000990189', 'DEMO-FIR-001', '9000990189', '9000990189', 'PHONE_NUMBER', 'Phone identified across FIR and CDR', '{}'::jsonb, 0.99, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-veh-UP32AB2618', 'DEMO-FIR-001', 'UP 32 AB 2618', 'UP32AB2618', 'VEHICLE', 'Vehicle observed in FIR and surveillance', '{}'::jsonb, 0.95, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-upi-demohub', 'DEMO-FIR-001', 'demohub26189@upi', 'demohub26189@upi', 'UPI_ID', 'Payment handle in FIR and transactions', '{}'::jsonb, 0.99, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-phone-peer', 'DEMO-FIR-001', '9876502618', '9876502618', 'PHONE_NUMBER', 'Co-conspirator phone from CDR', '{}'::jsonb, 0.97, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-upi-mule', 'DEMO-FIR-001', 'mule26189@ybl', 'mule26189@ybl', 'UPI_ID', 'Mule UPI from transaction log', '{}'::jsonb, 0.98, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-cr-001', 'DEMO-FIR-001', 'CR-DEMO-001: Courier Phishing & Impersonation (IPC 420)', 'cr-demo-001: courier phishing & impersonation (ipc 420)', 'CRIMINAL_RECORD', 'Prior criminal history record', '{}'::jsonb, 0.96, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-loc-charbagh', 'DEMO-FIR-001', 'Charbagh Bus Stand, Lucknow', 'charbagh bus stand, lucknow', 'LOCATION', 'Surveillance sighting location', '{}'::jsonb, 0.95, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-sm-suresh', 'DEMO-FIR-001', '@suresh_courier_ops', '@suresh_courier_ops', 'SOCIAL_HANDLE', 'Telegram handle attributed to Suresh Sharma', '{}'::jsonb, 0.94, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-sm-kanpur', 'DEMO-FIR-001', '@kanpur_dispatch_2618', '@kanpur_dispatch_2618', 'SOCIAL_HANDLE', 'Mentioned dispatch channel', '{}'::jsonb, 0.92, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-int-001', 'DEMO-FIR-001', 'INT-DEMO-001: State Cyber Intelligence Cell (CROSS_DISTRICT_HUB)', 'int-demo-001: state cyber intelligence cell (cross_district_hub)', 'INTELLIGENCE_REPORT', 'Intelligence dossier linking Suresh Sharma across districts', '{}'::jsonb, 0.96, 'CONFIRMED'),
    ('ent-DEMO-FIR-001-org-cyber', 'DEMO-FIR-001', 'State Cyber Intelligence Cell', 'state cyber intelligence cell', 'ORGANIZATION', 'Reporting intelligence agency', '{}'::jsonb, 0.95, 'CONFIRMED'),
    ('ent-DEMO-FIR-002-priya_verma', 'DEMO-FIR-002', 'Priya Verma', 'priya verma', 'PERSON', 'Suspect in Kanpur marketplace fraud', '{}'::jsonb, 0.98, 'CONFIRMED'),
    ('ent-DEMO-FIR-002-phone-9000990189', 'DEMO-FIR-002', '9000990189', '9000990189', 'PHONE_NUMBER', 'Shared phone across Lucknow and Kanpur', '{}'::jsonb, 0.99, 'CONFIRMED'),
    ('ent-DEMO-FIR-002-veh-UP32AB2618', 'DEMO-FIR-002', 'UP 32 AB 2618', 'UP32AB2618', 'VEHICLE', 'Shared delivery vehicle', '{}'::jsonb, 0.95, 'CONFIRMED'),
    ('ent-DEMO-FIR-002-upi-demohub', 'DEMO-FIR-002', 'demohub26189@upi', 'demohub26189@upi', 'UPI_ID', 'Shared payment handle', '{}'::jsonb, 0.99, 'CONFIRMED')
ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING;

INSERT INTO relationships (id, case_id, source_entity_id, target_entity_id, relationship_type, description, properties, confidence_score)
VALUES
    ('rel-demo-fir-phone', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-suresh_sharma', 'ent-DEMO-FIR-001-phone-9000990189', 'USED_PHONE', 'Phone recorded in FIR DEMO-FIR-001', '{}'::jsonb, 0.98),
    ('rel-demo-fir-veh', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-suresh_sharma', 'ent-DEMO-FIR-001-veh-UP32AB2618', 'OWNS', 'Vehicle recorded in FIR DEMO-FIR-001', '{}'::jsonb, 0.95),
    ('rel-demo-fir-upi', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-suresh_sharma', 'ent-DEMO-FIR-001-upi-demohub', 'HAS_ACCOUNT', 'UPI handle recorded in FIR DEMO-FIR-001', '{}'::jsonb, 0.97),
    ('rel-demo-cdr-1', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-phone-9000990189', 'ent-DEMO-FIR-001-phone-peer', 'CALLED', 'CDR call record CDR-DEMO-001', '{"cdr_id":"CDR-DEMO-001","timestamp":"2026-01-15T02:10:00Z","duration":95}'::jsonb, 1.0),
    ('rel-demo-txn-1', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-upi-demohub', 'ent-DEMO-FIR-001-upi-mule', 'TRANSFERRED_TO', 'Financial transaction TXN-DEMO-001 (INR 48,500)', '{"transaction_id":"TXN-DEMO-001","timestamp":"2026-01-15T14:20:00Z","amount":48500.00}'::jsonb, 1.0),
    ('rel-demo-cr-1', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-suresh_sharma', 'ent-DEMO-FIR-001-cr-001', 'PRIOR_OFFENCE_IN', 'Criminal history CR-DEMO-001 (IPC 420)', '{"record_id":"CR-DEMO-001"}'::jsonb, 0.96),
    ('rel-demo-surv-1', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-suresh_sharma', 'ent-DEMO-FIR-001-loc-charbagh', 'SEEN_AT', 'Surveillance report SURV-DEMO-001 sighting', '{"record_id":"SURV-DEMO-001","timestamp":"2026-01-15T18:30:00Z"}'::jsonb, 0.95),
    ('rel-demo-sm-op', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-suresh_sharma', 'ent-DEMO-FIR-001-sm-suresh', 'OPERATES_HANDLE', 'Social media profile attribution SM-DEMO-001', '{"record_id":"SM-DEMO-001"}'::jsonb, 0.94),
    ('rel-demo-sm-men', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-sm-suresh', 'ent-DEMO-FIR-001-sm-kanpur', 'MENTIONS', 'Telegram mention SM-DEMO-001', '{"record_id":"SM-DEMO-001"}'::jsonb, 0.92),
    ('rel-demo-int-1', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-suresh_sharma', 'ent-DEMO-FIR-001-int-001', 'LINKED_BY_INTEL', 'Intelligence dossier INT-DEMO-001', '{"record_id":"INT-DEMO-001"}'::jsonb, 0.96),
    ('rel-demo-int-org', 'DEMO-FIR-001', 'ent-DEMO-FIR-001-int-001', 'ent-DEMO-FIR-001-org-cyber', 'REPORTED_BY', 'Reported by State Cyber Intelligence Cell', '{"record_id":"INT-DEMO-001"}'::jsonb, 0.95),
    ('rel-demo-2-phone', 'DEMO-FIR-002', 'ent-DEMO-FIR-002-priya_verma', 'ent-DEMO-FIR-002-phone-9000990189', 'USED_PHONE', 'Shared phone in DEMO-FIR-002', '{}'::jsonb, 0.98)
ON CONFLICT (id) DO NOTHING;

UPDATE cases c
SET entity_count = counts.entity_count,
    relationship_count = counts.relationship_count,
    updated_at = NOW()
FROM (
    SELECT
        c2.id,
        count(DISTINCT e.id)::integer AS entity_count,
        count(DISTINCT r.id)::integer AS relationship_count
    FROM cases c2
    LEFT JOIN entities e ON e.case_id = c2.id
    LEFT JOIN relationships r ON r.case_id = c2.id
    WHERE c2.id LIKE 'DEMO-FIR-%'
    GROUP BY c2.id
) counts
WHERE c.id = counts.id;
