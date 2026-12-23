INSERT INTO users (
    id, email, password_hash, full_name, role, badge_number, agency
) VALUES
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
