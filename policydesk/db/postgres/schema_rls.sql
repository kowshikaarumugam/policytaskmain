-- The next step for scale: PostgreSQL, where the DATABASE enforces tenant isolation.
-- Row Level Security (RLS) is a second lock behind the WHERE clauses in the code.
DROP TABLE IF EXISTS documents;
DROP ROLE IF EXISTS policydesk_app;

CREATE TABLE documents (
    tenant_id  text NOT NULL,
    id         text NOT NULL,
    title      text NOT NULL,
    department text NOT NULL,
    PRIMARY KEY (tenant_id, id)
);
CREATE INDEX idx_documents_tenant_dept ON documents (tenant_id, department);

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;

-- No tenant set means no rows (safe by default).
CREATE POLICY tenant_isolation ON documents
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

-- The application signs in as a role that is not the owner and not a superuser.
CREATE ROLE policydesk_app NOLOGIN;
GRANT SELECT, INSERT, UPDATE, DELETE ON documents TO policydesk_app;
