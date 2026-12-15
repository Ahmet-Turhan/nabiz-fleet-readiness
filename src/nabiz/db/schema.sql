-- NABIZ veritabanı şeması (Faz 2): sanal filo + Faz 1 tahminleri. Tüm filo verisi simulated.
-- Simülasyon çıktı tabloları Faz 3'te eklenecek. Bloklar GO ile ayrılır; script tekrar çalıştırılabilir.

DROP VIEW IF EXISTS dbo.v_engine_status_day0;
GO
-- Simülasyon tabloları filo tablolarına bağlı: önce onlar düşürülür (schema_simulation.sql yeniden kurar)
DROP TABLE IF EXISTS dbo.kit_inventory_daily, dbo.planned_removal, dbo.maintenance_event, dbo.kpi_daily,
    dbo.scenario_run, dbo.scenario;
GO
-- İş emirleri motorlara bağlı (schema_workorders.sql yeniden kurar)
DROP TABLE IF EXISTS dbo.decision_log, dbo.work_order;
GO
DROP TABLE IF EXISTS dbo.prediction_explanation, dbo.prediction, dbo.engine_flight, dbo.engine_truth,
    dbo.engine_installation, dbo.fault_mode_kit, dbo.engine, dbo.aircraft, dbo.module_kit, dbo.base;
GO

CREATE TABLE dbo.base (
    base_id                  VARCHAR(8)    NOT NULL PRIMARY KEY,
    name                     NVARCHAR(50)  NOT NULL,
    flight_class             TINYINT       NOT NULL UNIQUE,      -- N-CMAPSS uçuş sınıfı (1-3)
    aircraft_count           INT           NOT NULL CHECK (aircraft_count > 0),
    sorties_per_week         DECIMAL(5,2)  NOT NULL CHECK (sorties_per_week > 0),
    hours_per_sortie         DECIMAL(5,2)  NOT NULL,
    required_ready_fraction  DECIMAL(4,3)  NOT NULL CHECK (required_ready_fraction BETWEEN 0 AND 1),
    engine_change_bays       INT           NOT NULL CHECK (engine_change_bays >= 0),
    technician_teams         INT           NOT NULL CHECK (technician_teams >= 0)
);

CREATE TABLE dbo.aircraft (
    aircraft_id  VARCHAR(12) NOT NULL PRIMARY KEY,            -- kurgusal kuyruk numarası, ör. TRN-01
    base_id      VARCHAR(8)  NOT NULL REFERENCES dbo.base(base_id)
);
CREATE INDEX ix_aircraft_base ON dbo.aircraft(base_id);

CREATE TABLE dbo.engine (
    engine_id           VARCHAR(24) NOT NULL PRIMARY KEY,      -- <alt küme>_u<ünite> (iç anahtar)
    serial_number       VARCHAR(16) NOT NULL,                  -- kurgusal ESN, arayüzde görünen kimlik (D-061)
    source_subset       VARCHAR(16) NOT NULL,
    source_unit         INT         NOT NULL,
    flight_class        TINYINT     NOT NULL,
    base_id             VARCHAR(8)  NOT NULL REFERENCES dbo.base(base_id),
    location            VARCHAR(10) NOT NULL CHECK (location IN ('installed', 'depot')),
    flights_flown_day0  INT         NOT NULL CHECK (flights_flown_day0 >= 0),
    CONSTRAINT uq_engine_source UNIQUE (source_subset, source_unit),
    CONSTRAINT uq_engine_serial UNIQUE (serial_number)
);
CREATE INDEX ix_engine_base_location ON dbo.engine(base_id, location);

-- Gün 0 anında hangi motor hangi uçağın hangi pozisyonunda
CREATE TABLE dbo.engine_installation (
    engine_id    VARCHAR(24) NOT NULL PRIMARY KEY REFERENCES dbo.engine(engine_id),
    aircraft_id  VARCHAR(12) NOT NULL REFERENCES dbo.aircraft(aircraft_id),
    position     TINYINT     NOT NULL CHECK (position IN (1, 2)),
    CONSTRAINT uq_installation_slot UNIQUE (aircraft_id, position)
);

-- Sadece simülasyonun bildiği gerçek değerler: değerlendirme ve K8 için, API teşhis olarak göstermez
CREATE TABLE dbo.engine_truth (
    engine_id                 VARCHAR(24) NOT NULL PRIMARY KEY REFERENCES dbo.engine(engine_id),
    true_fault_mode           VARCHAR(24) NOT NULL,
    total_flights             INT         NOT NULL CHECK (total_flights > 0),
    degradation_onset_flight  INT         NULL
);

-- Uçuş başına sensör özetleri (uçuş koşulundan arındırılmış kalıntılar), trend grafikleri için
CREATE TABLE dbo.engine_flight (
    engine_id    VARCHAR(24) NOT NULL REFERENCES dbo.engine(engine_id),
    flight_no    INT         NOT NULL,
    alt_max      REAL, mach_mean REAL,
    r_T50_mean   REAL, r_T48_mean REAL, r_T30_mean REAL, r_Nc_mean REAL, r_Ps30_mean REAL, r_Wf_mean REAL,
    CONSTRAINT pk_engine_flight PRIMARY KEY (engine_id, flight_no)
);

-- Out-of-fold tahminler: her motor, onu eğitimde görmemiş modelden (D-019)
CREATE TABLE dbo.prediction (
    engine_id             VARCHAR(24) NOT NULL,
    flight_no             INT         NOT NULL,
    cv_fold               TINYINT     NOT NULL,
    rul_low               REAL        NOT NULL,                -- karar için temkinli alt sınır
    rul_mid               REAL        NOT NULL,
    rul_high              REAL        NOT NULL,
    rul_low_05            REAL        NOT NULL,                -- daha temkinli alt sınır (5. yüzdelik, D-035)
    rul_high_95           REAL        NOT NULL,
    p_fan REAL NOT NULL, p_hpc REAL NOT NULL, p_hpt REAL NOT NULL, p_lpt REAL NOT NULL,
    p_lpc_hpc REAL NOT NULL, p_hpt_lpt REAL NOT NULL, p_all_modules REAL NOT NULL,
    predicted_fault_mode  VARCHAR(24) NOT NULL,
    predicted_fault_prob  REAL        NOT NULL,
    CONSTRAINT pk_prediction PRIMARY KEY (engine_id, flight_no),
    CONSTRAINT fk_prediction_flight FOREIGN KEY (engine_id, flight_no) REFERENCES dbo.engine_flight(engine_id, flight_no),
    CONSTRAINT ck_prediction_order CHECK (rul_low >= 0 AND rul_low <= rul_mid AND rul_mid <= rul_high
                                         AND rul_low_05 >= 0 AND rul_low_05 <= rul_high_95)
);

-- SHAP: her uçuş için en etkili 5 özellik
CREATE TABLE dbo.prediction_explanation (
    engine_id   VARCHAR(24) NOT NULL,
    flight_no   INT         NOT NULL,
    [rank]      TINYINT     NOT NULL CHECK ([rank] BETWEEN 1 AND 5),
    feature     VARCHAR(48) NOT NULL,
    shap_value  REAL        NOT NULL,                          -- uçuş cinsinden RUL katkısı
    CONSTRAINT pk_prediction_explanation PRIMARY KEY (engine_id, flight_no, [rank]),
    CONSTRAINT fk_explanation_prediction FOREIGN KEY (engine_id, flight_no) REFERENCES dbo.prediction(engine_id, flight_no)
);

CREATE TABLE dbo.module_kit (
    kit_id          VARCHAR(8)   NOT NULL PRIMARY KEY,
    initial_stock   INT          NOT NULL CHECK (initial_stock >= 0),
    lead_time_days  INT          NOT NULL CHECK (lead_time_days >= 0),
    kit_cost        DECIMAL(6,2) NOT NULL                       -- göreli birim
);

CREATE TABLE dbo.fault_mode_kit (
    fault_mode  VARCHAR(24) NOT NULL,
    kit_id      VARCHAR(8)  NOT NULL REFERENCES dbo.module_kit(kit_id),
    CONSTRAINT pk_fault_mode_kit PRIMARY KEY (fault_mode, kit_id)
);
GO

-- Gün 0 durumu: takılı motorlar, uçakları ve o anki (son uçuştan sonraki) tahminleri
CREATE VIEW dbo.v_engine_status_day0 AS
SELECT e.engine_id, e.base_id, i.aircraft_id, i.position, e.flights_flown_day0,
       p.rul_low, p.rul_mid, p.rul_high, p.predicted_fault_mode, p.predicted_fault_prob
FROM dbo.engine e
JOIN dbo.engine_installation i ON i.engine_id = e.engine_id
JOIN dbo.prediction p ON p.engine_id = e.engine_id AND p.flight_no = e.flights_flown_day0;
GO
