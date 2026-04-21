USE [notesapp_db];
GO

IF NOT EXISTS (SELECT 1 FROM dbo.note_users WHERE display_name = N'Analyst 1')
BEGIN
    INSERT INTO dbo.note_users (display_name) VALUES (N'Analyst 1');
END;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.note_users WHERE display_name = N'PM Lead')
BEGIN
    INSERT INTO dbo.note_users (display_name) VALUES (N'PM Lead');
END;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.companies WHERE name = N'Acme SaaS' AND company_type = 'deal_pipeline')
BEGIN
    INSERT INTO dbo.companies (name, company_type) VALUES (N'Acme SaaS', 'deal_pipeline');
END;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.companies WHERE name = N'Orbit Logistics' AND company_type = 'portfolio')
BEGIN
    INSERT INTO dbo.companies (name, company_type) VALUES (N'Orbit Logistics', 'portfolio');
END;
GO

