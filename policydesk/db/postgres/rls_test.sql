-- Seed sample rows as table owner before switching to the non-owner app role.
INSERT INTO documents (tenant_id, id, title, department) VALUES
    ('acme', 'doc-1', 'Acme leave', 'hr'),
    ('globex', 'doc-2', 'Globex leave', 'hr');

SET ROLE policydesk_app;

\echo 'no tenant set: expect 0'
RESET app.tenant_id;
SELECT count(*) FROM documents;

\echo 'tenant acme: expect only Acme leave'
SET app.tenant_id = 'acme';
SELECT title FROM documents ORDER BY id;

\echo 'try to change another tenant: expect UPDATE 0'
UPDATE documents SET title = 'Hacked' WHERE tenant_id = 'globex';

\echo 'try to insert for another tenant: expect an error'
INSERT INTO documents (tenant_id, id, title, department)
VALUES ('globex', 'doc-3', 'Spoofed doc', 'hr');

RESET ROLE;
