INSERT OR IGNORE INTO departments (name, description) VALUES
    ('General Medicine', 'Primary care and general medical consultations'),
    ('Cardiology', 'Heart and cardiovascular care'),
    ('Laboratory', 'Diagnostic laboratory services');

INSERT OR IGNORE INTO rates (name, amount) VALUES
    ('Consultation', 500.00),
    ('General Lab Test', 300.00),
    ('Other Charges', 0.00);
