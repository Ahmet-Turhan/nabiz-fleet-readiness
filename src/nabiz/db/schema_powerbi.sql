-- Power BI yönetim raporu için salt-okunur view'lar (Faz 4c). Tablolara dokunmaz.
-- Ağır günlük tablolar (kpi_daily, maintenance_event) seed'ler üzerinden haftalık toplanır.
-- Kurulum: scripts/build_powerbi.py çalıştırır.

CREATE OR ALTER VIEW dbo.vw_pbi_scenario AS
SELECT s.scenario_id,
       COALESCE(l.label, s.name) AS scenario,
       s.name AS scenario_code,
       CASE WHEN d.has_detail = 1 THEN 'Report (30 replications)' ELSE 'Saved from Scenario lab' END AS scenario_source,
       -- Türkçe rapor için etiketler (Faz 7, C4); kayıtlı senaryoda kullanıcının verdiği ad
       COALESCE(l.label_tr, s.name) AS scenario_tr,
       CASE WHEN d.has_detail = 1 THEN N'Rapor (30 tekrar)' ELSE N'Senaryo laboratuvarından kaydedildi' END AS scenario_source_tr,
       s.params_json AS parameters,
       CAST(s.lower_quantile AS FLOAT) AS lower_quantile,
       s.created_at,
       COALESCE(l.sort_order, 100 + s.scenario_id) AS sort_order
FROM dbo.scenario s
OUTER APPLY (SELECT MAX(CAST(r.has_detail AS INT)) AS has_detail FROM dbo.scenario_run r WHERE r.scenario_id = s.scenario_id) d
LEFT JOIN (VALUES
    ('baseline', 'Normal conditions', N'Normal koşullar', 1),
    ('lead_time_x2', 'Kit lead time x2', N'Kit teslim süresi x2', 2),
    ('tempo_+30%', 'Flight tempo +30 %', N'Uçuş temposu +%30', 3),
    ('tempo_+30%_and_lead_time_x2', 'Tempo +30 % and lead time x2', N'Tempo +%30 ve teslim süresi x2', 4),
    ('one_bay_per_base', 'One engine-change bay per base', N'Üs başına tek motor değişim hangarı', 5),
    ('capacity_crunch', 'Capacity crunch: 1 bay, slow changes, tempo +30 %', N'Kapasite sıkışması: 1 hangar, yavaş değişim, tempo +%30', 6),
    ('capacity_crunch_2bays', 'Capacity crunch with 2 bays', N'Kapasite sıkışması, 2 hangar', 7),
    ('bound_q05_baseline', 'Stricter bound (q05), normal', N'Daha sıkı alt sınır (q05), normal', 8),
    ('bound_q05_tempo_+30%', 'Stricter bound (q05), tempo +30 %', N'Daha sıkı alt sınır (q05), tempo +%30', 9)
) AS l(code, label, label_tr, sort_order) ON l.code = s.name;
GO

CREATE OR ALTER VIEW dbo.vw_pbi_policy AS
SELECT policy, label AS policy_label, sort_order, is_main, label_tr AS policy_label_tr
FROM (VALUES
    ('optimized', 'Optimized (recommended)', 1, 1, N'Optimize (önerilen)'),
    ('rule_based', 'Rule-based', 2, 1, N'Kural tabanlı'),
    ('optimized_no_preorder', 'Optimized, reactive kit orders', 3, 0, N'Optimize, kit siparişi sökümde'),
    ('rule_based_preorder', 'Rule-based, kit pre-ordering', 4, 0, N'Kural tabanlı, kit ön siparişli')
) AS p(policy, label, sort_order, is_main, label_tr);
GO

CREATE OR ALTER VIEW dbo.vw_pbi_base AS
SELECT base_id, name AS base_name, CAST(required_ready_fraction AS FLOAT) AS required_ready_fraction,
       engine_change_bays, aircraft_count,
       CASE base_id WHEN 'AIR' THEN N'Nakliye Üssü' WHEN 'PAT' THEN N'Devriye Üssü' WHEN 'TRN' THEN N'Eğitim Üssü'
            ELSE name END AS base_name_tr
FROM dbo.base;
GO

-- Bir satır = bir senaryo x politika x seed koşusu (yıllık özet KPI'lar)
CREATE OR ALTER VIEW dbo.vw_pbi_run AS
SELECT run_id, scenario_id, policy, seed, has_detail,
       CAST(readiness_mean AS FLOAT) AS readiness_mean, shortfall_days, removals, unscheduled_removals,
       CAST(unscheduled_rate AS FLOAT) AS unscheduled_rate, CAST(wasted_life_mean AS FLOAT) AS wasted_life_mean,
       CAST(aircraft_down_days AS FLOAT) AS aircraft_down_days, CAST(total_cost AS FLOAT) AS total_cost,
       kit_zero_stock_days, CAST(kit_wait_mean AS FLOAT) AS kit_wait_mean,
       CAST(stock_investment_mean AS FLOAT) AS stock_investment_mean
FROM dbo.scenario_run;
GO

-- Haftalık hazırlık ve risk dağılımı (detaylı koşular, seed'ler toplanmış). Oranlar ölçülerde SUM/SUM ile hesaplanır.
-- Takılı motor sayısı = uçak x (uçak başına motor); oran gün-0 kurulumundan okunur (config'e bağımlı sabit yok).
CREATE OR ALTER VIEW dbo.vw_pbi_readiness_weekly AS
SELECT r.scenario_id, r.policy, k.base_id,
       k.[day] / 7 + 1 AS week,
       COUNT(*) AS run_days,
       SUM(k.ready) AS ready_aircraft_days,
       SUM(k.assigned) AS assigned_aircraft_days,
       SUM(CAST(k.below_demand AS INT)) AS below_demand_days,
       SUM(k.in_maintenance) AS in_maintenance_days,
       SUM(k.nmcm) AS nmcm_aircraft_days,
       SUM(k.nmcs) AS nmcs_aircraft_days,
       SUM(k.critical) AS critical_engine_days,
       SUM(k.warning) AS warning_engine_days,
       SUM(k.assigned * e.per_aircraft - k.critical - k.warning) AS normal_engine_days,
       SUM(k.critical_backlog) AS critical_backlog_days,
       SUM(k.spares) AS spare_engine_days
FROM dbo.kpi_daily k
JOIN dbo.scenario_run r ON r.run_id = k.run_id
CROSS JOIN (SELECT COUNT(*) / (SELECT COUNT(*) FROM dbo.aircraft) AS per_aircraft FROM dbo.engine_installation) e
GROUP BY r.scenario_id, r.policy, k.base_id, k.[day] / 7 + 1;
GO

-- Haftalık bakım yükü: söküm ve kit olayları (detaylı koşular, seed'ler toplanmış)
CREATE OR ALTER VIEW dbo.vw_pbi_maintenance_weekly AS
SELECT r.scenario_id, r.policy, COALESCE(m.base_id, 'DEPOT') AS base_id,
       CAST(FLOOR(m.[day] / 7) AS INT) + 1 AS week,
       m.event_type,
       COUNT(*) AS events,
       SUM(COALESCE(m.kit_wait_days, 0)) AS kit_wait_days,
       SUM(m.cost) AS cost
FROM dbo.maintenance_event m
JOIN dbo.scenario_run r ON r.run_id = m.run_id
WHERE m.event_type IN ('scheduled_removal', 'unscheduled_removal', 'kit_issue')
GROUP BY r.scenario_id, r.policy, COALESCE(m.base_id, 'DEPOT'), CAST(FLOOR(m.[day] / 7) AS INT) + 1, m.event_type;
GO

-- Hafta boyutu: iki haftalık tabloyu aynı eksende birleştirir (ufuk kpi_daily'den okunur)
CREATE OR ALTER VIEW dbo.vw_pbi_week AS
SELECT TOP ((SELECT ISNULL(MAX([day]), 0) FROM dbo.kpi_daily) / 7 + 1)
       CAST(ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS INT) AS week
FROM sys.all_objects;
GO
