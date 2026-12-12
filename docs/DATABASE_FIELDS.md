# Veritabanı sözlüğü

Kaynak: SQLAlchemy modelleri ve Alembic migration dosyaları. PostGIS tabloları bu listeye dahil değildir.

Uygulama tabloları: 27. Kimlikler UUID, coğrafi alanlar WGS84 geography türündedir.

## action_tokens

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| user_id | UUID | Hayır | users.id |
| org_id | UUID | Evet | organizations.id |
| purpose | VARCHAR | Hayır |  |
| token_hash | VARCHAR(64) | Hayır |  |
| expires_at | DATETIME | Hayır |  |
| used_at | DATETIME | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |

## audit_logs

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| user_id | UUID | Evet | users.id |
| action | VARCHAR | Hayır |  |
| entity_type | VARCHAR | Evet |  |
| entity_id | UUID | Evet |  |
| details | JSONB | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id |

## auth_sessions

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| user_id | UUID | Hayır | memberships.user_id, users.id |
| org_id | UUID | Hayır | memberships.org_id, organizations.id |
| token_hash | VARCHAR(64) | Hayır |  |
| csrf_hash | VARCHAR(64) | Hayır |  |
| expires_at | DATETIME | Hayır |  |
| revoked_at | DATETIME | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |

## candidate_patches

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| run_id | UUID | Hayır | optimization_runs.id |
| patch_index | INTEGER | Hayır |  |
| affected_vehicle_ids | ARRAY | Hayır |  |
| covered_new_order_ids | ARRAY | Hayır |  |
| routes | JSONB | Hayır |  |
| delta_cost | NUMERIC(12, 2) | Hayır |  |
| changed_assignments | INTEGER | Hayır |  |
| is_feasible | BOOLEAN | Hayır |  |
| violations | JSONB | Hayır |  |
| generator | VARCHAR | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | optimization_runs.org_id, organizations.id |

## datasets

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| name | TEXT | Hayır |  |
| snapshot | JSONB | Hayır |  |
| content_hash | VARCHAR(64) | Hayır |  |
| created_by | UUID | Hayır | users.id |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id |

## depots

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| name | TEXT | Hayır |  |
| address_text | TEXT | Hayır |  |
| open_time | TIME | Hayır |  |
| close_time | TIME | Hayır |  |
| loading_time_s | INTEGER | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id |
| location | geography(POINT,4326) | Hayır |  |

## events

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| type | VARCHAR | Hayır |  |
| payload | JSONB | Hayır |  |
| occurred_at | DATETIME | Hayır |  |
| received_at | DATETIME | Hayır |  |
| sequence | BIGINT | Hayır |  |
| client_event_id | VARCHAR(100) | Evet |  |
| base_plan_version_id | UUID | Evet | plan_versions.id |
| handled_run_id | UUID | Evet | optimization_runs.id |
| created_by | UUID | Hayır | users.id |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | optimization_runs.org_id, organizations.id, plan_versions.org_id |

## experiments

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| name | TEXT | Hayır |  |
| trigger_event_id | UUID | Evet | events.id |
| base_plan_version_id | UUID | Evet | plan_versions.id |
| dataset_id | UUID | Evet | datasets.id |
| candidate_pool_hash | VARCHAR(64) | Evet |  |
| solver_modes | ARRAY | Hayır |  |
| status | VARCHAR | Hayır |  |
| created_by | UUID | Hayır | users.id |
| config | JSONB | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | datasets.org_id, events.org_id, organizations.id, plan_versions.org_id |

## idempotency_records

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| user_id | UUID | Hayır | users.id |
| key | VARCHAR(100) | Hayır |  |
| path | VARCHAR | Hayır |  |
| body_hash | VARCHAR(64) | Hayır |  |
| response | JSONB | Evet |  |
| status_code | INTEGER | Evet |  |
| expires_at | DATETIME | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id |

## login_attempts

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| key_hash | VARCHAR(64) | Hayır |  |
| succeeded | BOOLEAN | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |

## mail_outbox

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| token_id | UUID | Hayır | action_tokens.id |
| status | VARCHAR | Hayır |  |
| attempts | INTEGER | Hayır |  |
| next_attempt_at | DATETIME | Hayır |  |
| sent_at | DATETIME | Evet |  |
| last_error | TEXT | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |

## memberships

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| user_id | UUID | Hayır | users.id |
| role | VARCHAR(6) | Hayır |  |
| status | VARCHAR | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id |

## optimization_runs

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| kind | VARCHAR(12) | Hayır |  |
| hidden_at | DATETIME | Evet |  |
| solver_mode | VARCHAR(19) | Hayır |  |
| status | VARCHAR(18) | Hayır |  |
| outcome | VARCHAR | Evet |  |
| base_plan_version_id | UUID | Evet | plan_versions.id |
| result_plan_version_id | UUID | Evet | plan_versions.id |
| trigger_event_id | UUID | Evet | events.id |
| experiment_id | UUID | Evet | experiments.id |
| dataset_id | UUID | Evet | datasets.id |
| change_budget | INTEGER | Evet |  |
| quantum_config | JSONB | Evet |  |
| config | JSONB | Hayır |  |
| snapshot | JSONB | Evet |  |
| snapshot_hash | VARCHAR(64) | Evet |  |
| base_revision | INTEGER | Hayır |  |
| metrics | JSONB | Hayır |  |
| timing | JSONB | Hayır |  |
| error_code | VARCHAR | Evet |  |
| error_message | TEXT | Evet |  |
| created_by | UUID | Hayır | users.id |
| started_at | DATETIME | Evet |  |
| finished_at | DATETIME | Evet |  |
| worker_id | VARCHAR | Evet |  |
| heartbeat_at | DATETIME | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | datasets.org_id, events.org_id, experiments.org_id, organizations.id, plan_versions.org_id, plan_versions.org_id |

## orders

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| external_id | VARCHAR(64) | Hayır |  |
| customer_name | TEXT | Hayır |  |
| address_text | TEXT | Hayır |  |
| district | TEXT | Hayır |  |
| city | TEXT | Hayır |  |
| weight_g | INTEGER | Hayır |  |
| volume_cm3 | INTEGER | Hayır |  |
| service_time_s | INTEGER | Hayır |  |
| ready_at | DATETIME | Evet |  |
| window_start | DATETIME | Hayır |  |
| window_end | DATETIME | Hayır |  |
| status | VARCHAR(13) | Hayır |  |
| location_verified | BOOLEAN | Hayır |  |
| priority | VARCHAR | Hayır |  |
| loaded_vehicle_id | UUID | Evet | vehicles.id |
| updated_at | DATETIME | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id, vehicles.org_id |
| location | geography(POINT,4326) | Hayır |  |

## organizations

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| name | TEXT | Hayır |  |
| revision | INTEGER | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |

## patch_pools

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| experiment_id | UUID | Evet | experiments.id |
| content_hash | VARCHAR(64) | Hayır |  |
| snapshot_hash | VARCHAR(64) | Hayır |  |
| payload | JSONB | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | experiments.org_id, organizations.id |

## plan_versions

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| version_no | INTEGER | Hayır |  |
| status | VARCHAR(10) | Hayır |  |
| parent_version_id | UUID | Evet | plan_versions.id |
| source_run_id | UUID | Evet | optimization_runs.id |
| plan_date | DATE | Hayır |  |
| base_revision | INTEGER | Hayır |  |
| total_distance_m | INTEGER | Hayır |  |
| total_duration_s | INTEGER | Hayır |  |
| total_cost | NUMERIC(12, 2) | Hayır |  |
| changed_assignments | INTEGER | Hayır |  |
| created_by | UUID | Hayır | users.id |
| published_at | DATETIME | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | optimization_runs.org_id, organizations.id, plan_versions.org_id |

## quantum_executions

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| run_id | UUID | Hayır | optimization_runs.id |
| backend | VARCHAR | Hayır |  |
| n_qubits | INTEGER | Hayır |  |
| p | INTEGER | Hayır |  |
| warm_start | BOOLEAN | Hayır |  |
| shots_per_eval | INTEGER | Evet |  |
| final_shots | INTEGER | Hayır |  |
| optimizer | VARCHAR | Hayır |  |
| n_evaluations | INTEGER | Hayır |  |
| optimal_params | ARRAY | Hayır |  |
| best_energy | FLOAT | Evet |  |
| qubo | JSONB | Hayır |  |
| bit_order | ARRAY | Hayır |  |
| counts | JSONB | Hayır |  |
| prob_optimal | FLOAT | Evet |  |
| raw_feasible_rate | FLOAT | Evet |  |
| timing | JSONB | Hayır |  |
| seed | INTEGER | Evet |  |
| provider_job_id | VARCHAR | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | optimization_runs.org_id, organizations.id |

## registration_requests

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| user_id | UUID | Hayır | users.id |
| requested_role | VARCHAR(6) | Hayır |  |
| status | VARCHAR(20) | Hayır |  |
| resolved_role | VARCHAR(6) | Evet |  |
| reviewed_by | UUID | Evet | memberships.user_id, users.id |
| reviewed_at | DATETIME | Evet |  |
| rejection_reason | TEXT | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | memberships.org_id, organizations.id |

## route_stops

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| route_id | UUID | Hayır | routes.id |
| sequence | INTEGER | Hayır |  |
| stop_type | VARCHAR | Hayır |  |
| order_id | UUID | Evet | orders.id |
| arrival_at | DATETIME | Hayır |  |
| service_start_at | DATETIME | Hayır |  |
| departure_at | DATETIME | Hayır |  |
| load_weight_after_g | INTEGER | Hayır |  |
| load_volume_after_cm3 | INTEGER | Hayır |  |
| is_locked | BOOLEAN | Hayır |  |
| delivered_at | DATETIME | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | orders.org_id, organizations.id, routes.org_id |
| location | geography(POINT,4326) | Hayır |  |

## routes

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| plan_version_id | UUID | Hayır | plan_versions.id |
| vehicle_id | UUID | Hayır | vehicles.id |
| wave_no | INTEGER | Hayır |  |
| start_at | DATETIME | Hayır |  |
| end_at | DATETIME | Hayır |  |
| distance_m | INTEGER | Hayır |  |
| duration_s | INTEGER | Hayır |  |
| geometry | geography(LINESTRING,4326) | Evet |  |
| load_weight_g | INTEGER | Hayır |  |
| load_volume_cm3 | INTEGER | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id, plan_versions.org_id, vehicles.org_id |

## run_events

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| run_id | UUID | Hayır | optimization_runs.id |
| sequence | BIGINT | Hayır |  |
| status | VARCHAR(18) | Hayır |  |
| message | TEXT | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | optimization_runs.org_id, organizations.id |

## system_settings

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| default_change_budget | INTEGER | Hayır |  |
| max_qubits | INTEGER | Hayır |  |
| max_total_shots | INTEGER | Hayır |  |
| default_mode | VARCHAR | Hayır |  |
| osrm_enabled | BOOLEAN | Hayır |  |
| osrm_base_url | VARCHAR | Hayır |  |
| road_factor | NUMERIC(4, 2) | Hayır |  |
| avg_speed_kmh | NUMERIC(5, 1) | Hayır |  |
| notifications | BOOLEAN | Hayır |  |
| updated_by | UUID | Evet | users.id |
| updated_at | DATETIME | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id |

## travel_matrices

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| provider | VARCHAR | Hayır |  |
| locations_hash | VARCHAR(64) | Hayır |  |
| size | INTEGER | Hayır |  |
| distances_m | ARRAY | Hayır |  |
| durations_s | ARRAY | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id |

## users

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| username | VARCHAR(40) | Hayır |  |
| email | VARCHAR(254) | Evet |  |
| full_name | TEXT | Hayır |  |
| password_hash | TEXT | Evet |  |
| role | VARCHAR(6) | Hayır |  |
| is_active | BOOLEAN | Hayır |  |
| email_verified | BOOLEAN | Hayır |  |
| last_login_at | DATETIME | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |

## vehicle_states

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| vehicle_id | UUID | Hayır | vehicles.id |
| recorded_at | DATETIME | Hayır |  |
| status | VARCHAR | Hayır |  |
| delay_s | INTEGER | Hayır |  |
| current_route_id | UUID | Evet | routes.id |
| next_stop_sequence | INTEGER | Evet |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | organizations.id, routes.org_id, vehicles.org_id |
| location | geography(POINT,4326) | Hayır |  |

## vehicles

| Alan | Tür | Boş olabilir | İlişki |
|---|---|---|---|
| code | VARCHAR(64) | Hayır |  |
| name | TEXT | Hayır |  |
| driver_name | TEXT | Hayır |  |
| deleted_at | DATETIME | Evet |  |
| driver_user_id | UUID | Evet | memberships.user_id, users.id |
| capacity_weight_g | INTEGER | Hayır |  |
| capacity_volume_cm3 | INTEGER | Hayır |  |
| cost_per_km | NUMERIC(10, 2) | Hayır |  |
| fixed_cost | NUMERIC(10, 2) | Hayır |  |
| shift_start | TIME | Hayır |  |
| shift_end | TIME | Hayır |  |
| is_active | BOOLEAN | Hayır |  |
| color | VARCHAR(7) | Hayır |  |
| id | UUID | Hayır |  |
| created_at | DATETIME | Hayır |  |
| org_id | UUID | Hayır | memberships.org_id, organizations.id |
