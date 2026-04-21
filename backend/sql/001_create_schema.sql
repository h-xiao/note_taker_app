IF DB_ID(N'notesapp_db') IS NULL
BEGIN
    CREATE DATABASE [notesapp_db];
END;
GO

USE [notesapp_db];
GO

IF OBJECT_ID(N'dbo.note_users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.note_users (
        id INT IDENTITY(1,1) PRIMARY KEY,
        display_name NVARCHAR(120) NOT NULL UNIQUE,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_note_users_created_at DEFAULT SYSUTCDATETIME()
    );
END;
GO

IF OBJECT_ID(N'dbo.companies', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.companies (
        id INT IDENTITY(1,1) PRIMARY KEY,
        name NVARCHAR(255) NOT NULL,
        company_type VARCHAR(30) NOT NULL,
        is_archived BIT NOT NULL CONSTRAINT DF_companies_is_archived DEFAULT 0,
        archived_at DATETIME2 NULL,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_companies_created_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_companies_type CHECK (company_type IN ('deal_pipeline', 'portfolio')),
        CONSTRAINT UQ_companies_name_type UNIQUE (name, company_type)
    );
END;
GO

IF COL_LENGTH('dbo.companies', 'is_archived') IS NULL
BEGIN
    ALTER TABLE dbo.companies
        ADD is_archived BIT NOT NULL CONSTRAINT DF_companies_is_archived DEFAULT 0;
END;
GO

IF COL_LENGTH('dbo.companies', 'archived_at') IS NULL
BEGIN
    ALTER TABLE dbo.companies
        ADD archived_at DATETIME2 NULL;
END;
GO

IF OBJECT_ID(N'dbo.notes', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.notes (
        id BIGINT IDENTITY(1,1) PRIMARY KEY,
        category VARCHAR(30) NOT NULL,
        note_date DATE NOT NULL,
        content NVARCHAR(MAX) NOT NULL,
        include_in_weekly_agenda BIT NOT NULL CONSTRAINT DF_notes_include_weekly DEFAULT 0,
        user_id INT NOT NULL,
        company_id INT NULL,
        source_type VARCHAR(30) NOT NULL CONSTRAINT DF_notes_source_type DEFAULT 'manual',
        is_archived BIT NOT NULL CONSTRAINT DF_notes_is_archived DEFAULT 0,
        archived_at DATETIME2 NULL,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_notes_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2 NOT NULL CONSTRAINT DF_notes_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_notes_category CHECK (category IN ('weekly_generic', 'deal_pipeline', 'portfolio')),
        CONSTRAINT CK_notes_source_type CHECK (source_type IN ('manual', 'uploaded_text')),
        CONSTRAINT CK_notes_company_requirement CHECK (
            (category = 'weekly_generic' AND company_id IS NULL)
            OR (category IN ('deal_pipeline', 'portfolio') AND company_id IS NOT NULL)
        ),
        CONSTRAINT FK_notes_user FOREIGN KEY (user_id) REFERENCES dbo.note_users(id),
        CONSTRAINT FK_notes_company FOREIGN KEY (company_id) REFERENCES dbo.companies(id)
    );
END;
GO

IF COL_LENGTH('dbo.notes', 'is_archived') IS NULL
BEGIN
    ALTER TABLE dbo.notes
        ADD is_archived BIT NOT NULL CONSTRAINT DF_notes_is_archived DEFAULT 0;
END;
GO

IF COL_LENGTH('dbo.notes', 'archived_at') IS NULL
BEGIN
    ALTER TABLE dbo.notes
        ADD archived_at DATETIME2 NULL;
END;
GO

IF OBJECT_ID(N'dbo.quarterly_summaries', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.quarterly_summaries (
        id INT IDENTITY(1,1) PRIMARY KEY,
        company_id INT NOT NULL,
        [year] INT NOT NULL,
        [quarter] TINYINT NOT NULL,
        summary_text NVARCHAR(MAX) NOT NULL,
        sentiment VARCHAR(15) NOT NULL,
        themes_json NVARCHAR(MAX) NULL,
        risks_json NVARCHAR(MAX) NULL,
        note_ids_json NVARCHAR(MAX) NULL,
        generated_at DATETIME2 NOT NULL CONSTRAINT DF_qs_generated_at DEFAULT SYSUTCDATETIME(),
        model_name NVARCHAR(80) NOT NULL,
        CONSTRAINT CK_qs_quarter CHECK ([quarter] BETWEEN 1 AND 4),
        CONSTRAINT CK_qs_sentiment CHECK (sentiment IN ('positive', 'neutral', 'negative')),
        CONSTRAINT UQ_qs_company_period UNIQUE (company_id, [year], [quarter]),
        CONSTRAINT FK_qs_company FOREIGN KEY (company_id) REFERENCES dbo.companies(id)
    );
END;
GO

IF COL_LENGTH('dbo.quarterly_summaries', 'note_ids_json') IS NULL
BEGIN
    ALTER TABLE dbo.quarterly_summaries
        ADD note_ids_json NVARCHAR(MAX) NULL;
END;
GO

IF OBJECT_ID(N'dbo.note_edit_audit', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.note_edit_audit (
        id BIGINT IDENTITY(1,1) PRIMARY KEY,
        note_id BIGINT NOT NULL,
        edited_at DATETIME2 NOT NULL CONSTRAINT DF_note_edit_audit_edited_at DEFAULT SYSUTCDATETIME(),
        edited_by_user_id INT NOT NULL,
        changes_json NVARCHAR(MAX) NOT NULL,
        CONSTRAINT FK_note_edit_audit_note FOREIGN KEY (note_id) REFERENCES dbo.notes(id),
        CONSTRAINT FK_note_edit_audit_user FOREIGN KEY (edited_by_user_id) REFERENCES dbo.note_users(id)
    );
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_notes_note_date' AND object_id = OBJECT_ID(N'dbo.notes')
)
BEGIN
    CREATE INDEX IX_notes_note_date ON dbo.notes (note_date DESC);
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_note_edit_audit_note_edited_at' AND object_id = OBJECT_ID(N'dbo.note_edit_audit')
)
BEGIN
    CREATE INDEX IX_note_edit_audit_note_edited_at ON dbo.note_edit_audit (note_id, edited_at DESC);
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_notes_include_weekly_date' AND object_id = OBJECT_ID(N'dbo.notes')
)
BEGIN
    CREATE INDEX IX_notes_include_weekly_date ON dbo.notes (include_in_weekly_agenda, note_date DESC);
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_notes_company_date' AND object_id = OBJECT_ID(N'dbo.notes')
)
BEGIN
    CREATE INDEX IX_notes_company_date ON dbo.notes (company_id, note_date DESC);
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_notes_archived_date' AND object_id = OBJECT_ID(N'dbo.notes')
)
BEGIN
    CREATE INDEX IX_notes_archived_date ON dbo.notes (is_archived, note_date DESC, created_at DESC);
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_companies_type_archived_name' AND object_id = OBJECT_ID(N'dbo.companies')
)
BEGIN
    CREATE INDEX IX_companies_type_archived_name ON dbo.companies (company_type, is_archived, name);
END;
GO
