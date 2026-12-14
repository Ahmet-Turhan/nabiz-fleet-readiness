-- NABIZ simülasyon çıktı tabloları (Faz 3). Tüm veriler simulated. Script tekrar çalıştırılabilir.
-- Yükleme: python scripts/load_simulation.py

DROP TABLE IF EXISTS dbo.kit_inventory_daily, dbo.planned_removal, dbo.maintenance_event, dbo.kpi_daily,
    dbo.scenario_run, dbo.scenario;
GO

CREATE TABLE dbo.scenario (
    scenario_id     INT IDENTITY(1,1) PRIMARY KEY,
    name            VARCHAR(64)    NOT NULL UNIQUE,
    params_json     NVARCHAR(MAX)  NOT NULL,           -- baz config'e uygulanan değişiklikler
    lower_quantile  DECIMAL(4,3)   NOT NULL,           -- karar katmanının alt sınırı
    created_at      DATETIME2(0)   NOT NULL DEFAULT SYSUTCDATETIME()
);

-- Bir senaryo x politika x seed koşusu ve özet KPI'ları (kpi_definitions.md)
CREATE TABLE dbo.scenario_run (
    run_id                 INT IDENTITY(1,1) PRIMARY KEY,
    scenario_id            INT          NOT NULL REFERENCES dbo.scenario(scenario_id),
    policy                 VARCHAR(32)  NOT NULL,
    seed                   INT          NOT NULL,
    has_detail             BIT          NOT NULL,      -- günlük tablolar ve olaylar yazıldı mı
    readiness_mean         REAL NOT NULL,              -- K2, motor kaynaklı
    shortfall_days         INT  NOT NULL,              -- K3, üs-gün
    removals               INT  NOT NULL,
    unscheduled_removals   INT  NOT NULL,
    unscheduled_rate       REAL NOT NULL,              -- K7
    wasted_life_mean       REAL NOT NULL,              -- K8, sadece simülasyon
    aircraft_down_days     REAL NOT NULL,
    total_cost             REAL NOT NULL,              -- K9, göreli birim
    kit_zero_stock_days    INT  NOT NULL,              -- K10
    kit_wait_mean          REAL NOT NULL,              -- K10
    stock_investment_mean  REAL NOT NULL,
    CONSTRAINT uq_scenario_run UNIQUE (scenario_id, policy, seed)
);

CREATE TABLE dbo.kpi_daily (
    run_id            INT         NOT NULL REFERENCES dbo.scenario_run(run_id),
    [day]             SMALLINT    NOT NULL,
    base_id           VARCHAR(8)  NOT NULL REFERENCES dbo.base(base_id),
    assigned          SMALLINT    NOT NULL,
    ready             SMALLINT    NOT NULL,
    readiness         REAL        NOT NULL,
    below_demand      BIT         NOT NULL,
    in_maintenance    SMALLINT    NOT NULL,
    nmcm              SMALLINT    NOT NULL,            -- K11: bakımda (bay bekliyor veya değişimde)
    nmcs              SMALLINT    NOT NULL,            -- K12: yedek motor bekliyor
    critical          SMALLINT    NOT NULL,
    warning           SMALLINT    NOT NULL,
    critical_backlog  SMALLINT    NOT NULL,            -- K6
    spares            SMALLINT    NOT NULL,
    CONSTRAINT pk_kpi_daily PRIMARY KEY (run_id, [day], base_id),
    CONSTRAINT ck_kpi_daily_status CHECK (ready + nmcm + nmcs = assigned)
);

CREATE TABLE dbo.maintenance_event (
    event_id                BIGINT IDENTITY(1,1) PRIMARY KEY,
    run_id                  INT          NOT NULL REFERENCES dbo.scenario_run(run_id),
    [day]                   REAL         NOT NULL,
    end_day                 REAL         NOT NULL,
    event_type              VARCHAR(24)  NOT NULL CHECK (event_type IN
        ('scheduled_removal', 'unscheduled_removal', 'kit_issue', 'kit_preorder', 'overhaul_done')),
    base_id                 VARCHAR(8)   NULL,
    aircraft_id             VARCHAR(12)  NULL,         -- senaryoda uçak sayısı değişebilir: FK yok
    engine_id               VARCHAR(24)  NOT NULL REFERENCES dbo.engine(engine_id),
    replacement_engine_id   VARCHAR(24)  NULL,
    kit_id                  VARCHAR(8)   NULL REFERENCES dbo.module_kit(kit_id),
    kit_wait_days           REAL         NULL,
    flights_flown           INT          NULL,
    true_remaining_flights  INT          NULL,         -- sadece simülasyon (K8), API teşhis olarak göstermez
    cost                    REAL         NOT NULL
);
CREATE INDEX ix_event_run_type ON dbo.maintenance_event(run_id, event_type);

CREATE TABLE dbo.planned_removal (
    run_id       INT          NOT NULL REFERENCES dbo.scenario_run(run_id),
    plan_day     SMALLINT     NOT NULL,
    engine_id    VARCHAR(24)  NOT NULL REFERENCES dbo.engine(engine_id),
    planned_day  SMALLINT     NOT NULL,
    CONSTRAINT pk_planned_removal PRIMARY KEY (run_id, plan_day, engine_id)
);

CREATE TABLE dbo.kit_inventory_daily (
    run_id  INT         NOT NULL REFERENCES dbo.scenario_run(run_id),
    [day]   SMALLINT    NOT NULL,
    kit_id  VARCHAR(8)  NOT NULL REFERENCES dbo.module_kit(kit_id),
    stock   SMALLINT    NOT NULL,
    CONSTRAINT pk_kit_inventory_daily PRIMARY KEY (run_id, [day], kit_id)
);
GO
