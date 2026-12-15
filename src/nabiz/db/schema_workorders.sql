-- İş emirleri ve karar kaydı (Faz 7, C1, D-071). Simülasyonu değiştirmez.
-- Tekrar çalıştırılabilir: tablolar yoksa oluşturulur. Simülasyon yeniden yüklenince silinmez;
-- filo baştan üretilirse schema.sql bunları düşürür (motorlar değişir, eski iş emirleri anlamsız kalır).

IF OBJECT_ID('dbo.work_order') IS NULL
BEGIN
    CREATE TABLE dbo.work_order (
        work_order_id    INT IDENTITY PRIMARY KEY,
        engine_id        VARCHAR(24)  NOT NULL REFERENCES dbo.engine(engine_id),   -- arayüzde ESN görünür
        base_id          VARCHAR(8)   NOT NULL REFERENCES dbo.base(base_id),
        aircraft_id      VARCHAR(12)  NULL,                       -- depodaki motor için boş
        source           VARCHAR(8)   NOT NULL CHECK (source IN ('alert', 'plan', 'manual')),
        source_alert     VARCHAR(32)  NULL,                       -- ör. engine.critical_unplanned
        created_sim_day  SMALLINT     NOT NULL,
        planned_day      SMALLINT     NULL,                       -- planın önerdiği söküm günü
        kits             VARCHAR(64)  NULL,                       -- tahmini arızaya göre gerekli kitler
        assigned_bay     TINYINT      NULL,                       -- atama: hangar numarası
        assigned_day     SMALLINT     NULL,                       -- atama: simülasyon günü
        status           VARCHAR(10)  NOT NULL DEFAULT 'open'
                         CHECK (status IN ('open', 'assigned', 'completed', 'cancelled')),
        note             NVARCHAR(400) NULL,
        created_at       DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
        updated_at       DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
        CONSTRAINT ck_wo_alert    CHECK (source <> 'alert' OR source_alert IS NOT NULL),
        CONSTRAINT ck_wo_assigned CHECK (status NOT IN ('assigned', 'completed')
                                         OR (assigned_bay IS NOT NULL AND assigned_day IS NOT NULL))
    );
    -- Bir motorun aynı anda tek açık iş emri olabilir
    CREATE UNIQUE INDEX ux_wo_active_engine ON dbo.work_order(engine_id) WHERE status IN ('open', 'assigned');
    CREATE INDEX ix_wo_status ON dbo.work_order(status, base_id);
END
GO

-- Karar kaydı (iz kaydı): iş emrindeki her değişiklik; API yalnızca ekler, silmez ve değiştirmez
IF OBJECT_ID('dbo.decision_log') IS NULL
BEGIN
    CREATE TABLE dbo.decision_log (
        log_id         INT IDENTITY PRIMARY KEY,
        work_order_id  INT          NOT NULL REFERENCES dbo.work_order(work_order_id),
        action         VARCHAR(10)  NOT NULL CHECK (action IN ('created', 'assigned', 'completed', 'cancelled', 'note')),
        from_status    VARCHAR(10)  NULL,
        to_status      VARCHAR(10)  NOT NULL,
        role           VARCHAR(8)   NOT NULL CHECK (role IN ('planner', 'manager')),   -- demo rol seçicisinden
        sim_day        SMALLINT     NOT NULL,
        detail         NVARCHAR(400) NULL,
        created_at     DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME()
    );
    CREATE INDEX ix_log_wo ON dbo.decision_log(work_order_id, created_at);
END
GO
