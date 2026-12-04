DROP VIEW IF EXISTS model_input_base;
DROP VIEW IF EXISTS flight_transit_scenarios;

CREATE UNIQUE INDEX flight_id_idx ON flights(flight_id);
CREATE INDEX flight_service_split_idx ON flights(transit_service_date, analysis_split);
CREATE UNIQUE INDEX deadline_key_idx ON deadlines(destination_id, minimum_transfer_minutes, service_date);
CREATE INDEX deadline_day_idx ON deadlines(service_date);
CREATE UNIQUE INDEX baggage_match_flight_idx ON provisional_baggage_matches_2025(flight_id);

CREATE VIEW flight_transit_scenarios AS
SELECT f.flight_id, f.analysis_split, f.FL_DATE, f.OP_UNIQUE_CARRIER, f.ORIGIN,
       f.CRS_DEP_TIME, f.CRS_ARR_TIME, f.CRS_ELAPSED_TIME, f.transit_service_date,
       f.scheduled_gate_arrival_local, d.destination_id, d.minimum_transfer_minutes,
       COALESCE(d.status, 'missing_deadline') AS deadline_status, d.journey_type,
       d.sfo_departure_utc, d.destination_arrival_utc,
       (d.sfo_departure_epoch - f.scheduled_gate_epoch) / 60.0 AS gate_to_train_minutes,
       f.CANCELLED, f.DIVERTED, f.actual_timestamp_verified, f.ARR_DELAY
FROM flights f
LEFT JOIN deadlines d ON f.transit_service_date = d.service_date
WHERE f.scheduled_timestamp_verified = 1;

-- Outcomes live in a separate table/view from booking-time predictors.
CREATE VIEW model_input_base AS
SELECT flight_id, analysis_split, FL_DATE, OP_UNIQUE_CARRIER, ORIGIN,
       CRS_DEP_TIME, CRS_ARR_TIME, CRS_ELAPSED_TIME, transit_service_date,
       scheduled_gate_arrival_local, destination_id, minimum_transfer_minutes,
       journey_type, gate_to_train_minutes
FROM flight_transit_scenarios
WHERE deadline_status = 'available';
