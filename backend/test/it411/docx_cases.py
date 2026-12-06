"""Test-case ids for the IT411 System Test Log Sheet.

The ids are the ones already used by ``docs/it411/IT411_FinalProject_TrashVision.docx``
(UA-01, RP-06, APP-03, DEP-02, …). Every test in this suite is mapped to the
case it exercises, so the Excel log sheet and the document's log table can both
be generated from the run without inventing ids.

``EXTRA_CASES`` adds the cases the suite exercises that the first draft of the
document did not list; they continue each module's numbering (UA-11, DB-06, …)
and are appended to the log table in module order.

conftest.py attaches ``case_id`` to each test result through this module.
"""

from __future__ import annotations

# docx test-case id -> "file.py::test_name"
CASE_TO_TESTS: dict[str, list[str]] = {
    # ------------------------------------------------------------- User Account
    "UA-01": [
        "test_user_account.py::test_register_schema_accepts_the_mobile_payload",
    ],
    "UA-02": [
        "test_user_account.py::test_register_schema_requires_terms_version",
        "test_user_account.py::test_register_schema_rejects_unknown_role_field",
        "test_user_account.py::test_password_policy_enforces_length_bounds",
    ],
    "UA-03": [
        "test_user_account.py::test_register_refuses_an_email_that_already_has_an_account",
    ],
    "UA-04": [
        "test_user_account.py::test_login_issues_a_session_for_valid_credentials",
    ],
    "UA-05": [
        "test_user_account.py::test_login_refuses_a_wrong_password_without_leaking_which_field_failed",
    ],
    "UA-06": [
        "test_user_account.py::test_login_route_is_rate_limited_to_five_attempts_per_minute",
    ],
    "UA-07": [
        "test_user_account.py::test_verify_email_accepts_the_latest_valid_code",
    ],
    "UA-08": [
        "test_user_account.py::test_verify_email_requires_six_digit_code",
    ],
    "UA-09": [
        "test_user_account.py::test_user_list_requires_admin_role",
    ],
    "UA-10": [
        "test_user_account.py::test_admin_user_list_returns_the_accounts",
    ],
    "UA-11": [
        "test_user_account.py::test_profile_endpoint_requires_authentication",
        "test_user_account.py::test_profile_endpoint_returns_404_for_missing_user",
        "test_user_account.py::test_profile_endpoint_returns_public_fields",
        "test_user_account.py::test_profile_service_rejects_non_uuid_identifier",
    ],
    "UA-12": [
        "test_user_account.py::test_admin_self_deletion_is_refused",
    ],
    # ------------------------------------------------------------ Email Service
    "EM-01": [
        "test_email_service.py::test_verification_email_carries_code_and_ttl",
    ],
    "EM-02": [
        "test_email_service.py::test_reset_email_states_the_real_three_minute_lifetime",
    ],
    "EM-03": [
        "test_email_service.py::test_send_email_returns_false_when_smtp_is_unreachable",
        "test_email_service.py::test_send_email_returns_false_when_login_fails",
    ],
    "EM-04": [
        "test_email_service.py::test_expired_verification_code_is_refused",
        "test_email_service.py::test_verification_codes_live_for_ten_minutes",
    ],
    "EM-05": [
        "test_email_service.py::test_send_email_delivers_over_smtp_ssl",
        "test_email_service.py::test_send_email_sets_recipient_and_subject_headers",
    ],
    "EM-06": [
        "test_email_service.py::test_smtp_timeout_is_bounded",
    ],
    # ----------------------------------------------------------------- Database
    "DB-01": [
        "test_database.py::test_stamped_revision_is_a_known_migration",
        "test_database.py::test_database_is_at_the_repository_head_revision",
    ],
    "DB-02": [
        "test_database.py::test_postgis_extension_is_installed",
    ],
    "DB-03": [
        "test_database.py::test_core_tables_hold_expected_data",
    ],
    "DB-04": [
        "test_database.py::test_database_accepts_a_connection",
        "test_database.py::test_connection_pool_recycles_idle_sockets",
        "test_database.py::test_get_db_closes_its_session",
    ],
    "DB-05": [
        "test_database.py::test_all_model_tables_exist_in_the_database",
        "test_database.py::test_users_table_has_the_consent_columns",
    ],
    "DB-06": [
        "test_database.py::test_user_email_uniqueness_is_enforced",
        "test_database.py::test_report_idempotency_index_exists",
    ],
    # ------------------------------------------------------------------ Reports
    "RP-01": [
        "test_reports.py::test_submit_requires_authentication",
        "test_reports.py::test_submit_stores_a_photo_less_report_for_the_signed_in_owner",
    ],
    "RP-02": [
        "test_reports.py::test_submit_stores_a_photo_less_report_for_the_signed_in_owner",
    ],
    "RP-03": [
        "test_reports.py::test_submit_rejects_out_of_range_coordinates",
    ],
    "RP-04": [
        "test_reports.py::test_report_detail_rejects_malformed_uuid",
        "test_reports.py::test_submit_rejects_a_malformed_area_id",
    ],
    "RP-05": [
        "test_reports.py::test_submit_is_rate_limited_to_five_reports_per_minute",
    ],
    "RP-06": [
        "test_reports.py::test_public_feed_returns_reports",
        "test_reports.py::test_public_feed_rejects_zero_limit",
        "test_reports.py::test_public_feed_rejects_limit_above_cap",
    ],
    "RP-07": [
        "test_reports.py::test_public_feed_filters_by_status",
    ],
    "RP-08": [
        "test_reports.py::test_verification_returns_the_analysis_outcome",
    ],
    "RP-09": [
        "test_reports.py::test_invalid_status_value_is_refused",
    ],
    "RP-10": [
        "test_reports.py::test_status_update_is_admin_only",
        "test_reports.py::test_status_update_requires_authentication",
    ],
    "RP-11": [
        "test_reports.py::test_bulk_delete_purges_the_given_reports",
    ],
    "RP-12": [
        "test_reports.py::test_verification_stays_200_when_inference_fails",
    ],
    "RP-13": [
        "test_reports.py::test_report_detail_returns_404_for_unknown_id",
        "test_reports.py::test_history_requires_authentication",
    ],
    "RP-14": [
        "test_reports.py::test_submit_rejects_malformed_client_report_id",
        "test_reports.py::test_submit_caps_description_length",
    ],
    # --------------------------------------------------------------- Detections
    "DT-01": [
        "test_detections.py::test_process_requires_flight_id",
        "test_detections.py::test_process_rejects_malformed_flight_id",
    ],
    "DT-02": [
        "test_detections.py::test_batch_processing_is_admin_only",
    ],
    "DT-03": [
        "test_detections.py::test_cloudinary_upload_returns_the_secure_url",
    ],
    "DT-04": [
        "test_detections.py::test_model_declares_the_five_trash_classes",
    ],
    "DT-05": [
        "test_flights.py::test_stage_a_clustering_singletons_frames_without_gps",
    ],
    "DT-06": [
        "test_detections.py::test_stage_b_merges_overlapping_boxes_in_one_frame",
    ],
    "DT-07": [
        "test_detections.py::test_gps_is_read_from_the_frame_exif",
    ],
    "DT-08": [
        "test_detections.py::test_paged_read_returns_envelope",
        "test_detections.py::test_paged_item_carries_map_metadata",
        "test_detections.py::test_page_size_bounds_are_enforced",
    ],
    "DT-09": [
        "test_detections.py::test_waste_type_filter",
        "test_detections.py::test_typo_tolerant_search",
        "test_detections.py::test_unknown_search_term_returns_empty_set",
        "test_detections.py::test_fuzzy_matcher_tolerates_one_typo",
    ],
    "DT-10": [
        "test_detections.py::test_detail_rejects_malformed_uuid",
        "test_detections.py::test_detail_returns_404_for_unknown_id",
        "test_detections.py::test_delete_requires_authentication",
        "test_detections.py::test_delete_is_admin_only",
    ],
    # ------------------------------------------------------------------ Flights
    "FA-01": [
        "test_flights.py::test_admin_records_a_flight",
    ],
    "FA-02": [
        "test_flights.py::test_flight_creation_is_admin_only",
    ],
    "FA-03": [
        "test_flights.py::test_flight_list_requires_authentication",
        "test_flights.py::test_flight_list_returns_logs",
    ],
    "FA-04": [
        "test_flights.py::test_batch_upload_pipeline_extracts_frames_and_clusters_them",
        "test_flights.py::test_upload_batch_requires_files",
    ],
    "FA-05": [
        "test_flights.py::test_upload_batch_requires_authentication",
        "test_flights.py::test_upload_cap_error_shape_is_renderable",
    ],
    "FA-06": [
        "test_flights.py::test_admin_deletes_a_flight",
    ],
    "FA-07": [
        "test_flights.py::test_flight_detail_rejects_malformed_uuid",
        "test_flights.py::test_flight_detail_returns_404_for_unknown_flight",
        "test_flights.py::test_flight_detail_reports_pipeline_stats",
    ],
    # -------------------------------------------------------------------- Areas
    "AR-01": [
        "test_areas.py::test_admin_saves_a_drawn_polygon",
    ],
    "AR-02": [
        "test_areas.py::test_area_creation_is_admin_only",
        "test_areas.py::test_area_creation_requires_authentication",
    ],
    "AR-03": [
        "test_areas.py::test_public_area_list_returns_boundaries",
        "test_areas.py::test_area_list_is_available_to_anonymous_visitors",
        "test_areas.py::test_area_boundary_is_closed_geojson",
    ],
    "AR-04": [
        "test_areas.py::test_admin_deletes_an_area",
        "test_areas.py::test_area_delete_requires_authentication",
        "test_areas.py::test_area_delete_checks_authorization_before_the_id",
        "test_areas.py::test_area_delete_rejects_malformed_uuid",
    ],
    "AR-05": [
        "test_areas.py::test_overlapping_area_is_refused_with_409",
    ],
    "AR-06": [
        "test_areas.py::test_mobile_area_endpoint_matches_the_portal",
        "test_areas.py::test_mobile_area_payload_carries_boundary",
    ],
    # ------------------------------------------------------------- Map / Hexbins
    "MP-01": [
        "test_map_hexbins.py::test_hexbins_returns_tiles_and_aggregates",
    ],
    "MP-02": [
        "test_map_hexbins.py::test_accumulated_mode_covers_the_whole_year_window",
    ],
    "MP-03": [
        "test_map_hexbins.py::test_week_cutoff_is_cumulative",
    ],
    "MP-04": [
        "test_map_hexbins.py::test_hexbins_rejects_malformed_area_uuid",
    ],
    "MP-05": [
        "test_map_hexbins.py::test_hexbins_requires_month_and_year",
        "test_map_hexbins.py::test_hexbins_rejects_week_out_of_range",
        "test_map_hexbins.py::test_hexbins_rejects_unknown_mode",
    ],
    "MP-06": [
        "test_map_hexbins.py::test_threshold_filters_sparse_cells",
    ],
    "MP-07": [
        "test_mobile_app.py::test_offline_map_cache_and_shared_cci_scale",
        "test_map_hexbins.py::test_hex_grid_clamps_are_sane",
    ],
    "MP-08": [
        "test_map_hexbins.py::test_web_and_mobile_share_one_cache_key_contract",
    ],
    "MP-09": [
        "test_map_hexbins.py::test_tile_routes_are_rate_limited_to_sixty_per_minute",
    ],
    "MP-10": [
        "test_map_hexbins.py::test_both_clients_cache_the_map_payloads_for_offline_use",
    ],
    "MP-11": [
        "test_map_hexbins.py::test_drawer_batch_resolves_detection_ids",
        "test_map_hexbins.py::test_mobile_batch_rejects_invalid_id_list",
        "test_map_hexbins.py::test_mobile_tiles_endpoint_returns_tiles",
        "test_map_hexbins.py::test_image_collection_pins_share_the_tile_window",
        "test_map_hexbins.py::test_hexbin_pipeline_failure_is_an_opaque_500",
    ],
    # --------------------------------------------------------------------- Logs
    "LG-01": [
        "test_logs.py::test_trash_log_list_is_public",
    ],
    "LG-02": [
        "test_logs.py::test_dashboard_summary_contract",
        "test_logs.py::test_summary_weekly_trends_has_seven_days",
        "test_logs.py::test_summary_composition_sums_to_one_hundred",
        "test_logs.py::test_summary_area_cci_window_is_reported",
    ],
    "LG-03": [
        "test_logs.py::test_trash_log_excel_export_is_wired_to_the_xlsx_library",
    ],
    "LG-04": [
        "test_logs.py::test_logs_by_area_returns_only_that_area",
        "test_logs.py::test_logs_by_area_rejects_malformed_uuid",
    ],
    "LG-05": [
        "test_logs.py::test_update_trash_logs_creates_a_row_for_a_new_group",
        "test_logs.py::test_update_trash_logs_updates_an_existing_row",
    ],
    # ----------------------------------------------------------------- Insights
    "IN-01": [
        "test_insights.py::test_active_insights_contract",
        "test_insights.py::test_alert_payload_fields_and_severity",
        "test_insights.py::test_severity_bands_follow_the_cci_scale",
        "test_insights.py::test_area_without_boundary_is_never_critical",
        "test_insights.py::test_alert_message_covers_the_documented_edge_cases",
        "test_insights.py::test_previous_month_rolls_over_the_year",
    ],
    "IN-02": [
        "test_insights.py::test_admin_acknowledges_an_active_insight",
        "test_insights.py::test_acknowledge_requires_authentication",
        "test_insights.py::test_acknowledge_is_admin_only",
        "test_insights.py::test_acknowledge_rejects_malformed_uuid",
        "test_insights.py::test_acknowledge_returns_404_for_unknown_insight",
    ],
    "IN-03": [
        "test_insights.py::test_weekly_sweep_is_scheduled_and_guarded_by_the_env_flag",
    ],
    # --------------------------------------------------------------------- Chat
    "CH-01": [
        "test_chat.py::test_chat_forwards_trimmed_history_to_the_model",
    ],
    "CH-02": [
        "test_chat.py::test_model_failure_returns_a_generic_message_without_leaking_details",
    ],
    "CH-03": [
        "test_chat.py::test_chat_route_is_rate_limited_to_ten_messages_per_minute",
    ],
    "CH-04": [
        "test_chat.py::test_chat_replies_and_echoes_the_conversation",
        "test_chat.py::test_chat_rejects_non_uuid_conversation_id",
        "test_chat.py::test_chat_rejects_blank_message",
        "test_chat.py::test_chat_caps_message_length",
        "test_chat.py::test_chat_caps_history_turns",
        "test_chat.py::test_chat_rejects_unknown_history_role",
        "test_chat.py::test_chat_schema_rejects_a_missing_message",
        "test_chat.py::test_chat_schema_defaults_to_empty_history",
    ],
    # --------------------------------------------------------------- Mobile App
    "APP-01": [
        "test_mobile_app.py::test_login_stores_the_session_in_secure_storage",
    ],
    "APP-02": [
        "test_mobile_app.py::test_report_upload_sends_photo_and_idempotency_key",
    ],
    "APP-03": [
        "test_mobile_app.py::test_offline_outbox_is_durable_sqflite_storage",
    ],
    "APP-04": [
        "test_mobile_app.py::test_auto_sync_flushes_the_outbox_when_connectivity_returns",
    ],
    "APP-05": [
        "test_mobile_app.py::test_expired_session_clears_storage_and_returns_to_login",
    ],
    "APP-06": [
        "test_mobile_app.py::test_guest_reports_are_adopted_by_the_signed_in_account",
    ],
    "APP-07": [
        "test_mobile_app.py::test_offline_map_cache_and_shared_cci_scale",
    ],
    "APP-08": [
        "test_mobile_app.py::test_app_declares_the_packages_and_permissions_it_uses",
    ],
    # ---------------------------------------------------------------- Web Portal
    "WEB-01": [
        "test_web_portal.py::test_deployed_portal_serves_the_spa_shell",
    ],
    "WEB-02": [
        "test_web_portal.py::test_admin_routes_are_gated_by_the_role_hierarchy",
    ],
    "WEB-03": [
        "test_web_portal.py::test_map_area_drawing_persists_the_polygon",
    ],
    "WEB-04": [
        "test_web_portal.py::test_sector_drawer_requests_the_hex_cell_images",
    ],
    "WEB-05": [
        "test_web_portal.py::test_production_build_passes",
    ],
    "WEB-06": [
        "test_web_portal.py::test_offline_reload_uses_the_shared_cache_contract",
    ],
    "WEB-07": [
        "test_web_portal.py::test_deployed_portal_origin_is_allowed_by_the_api",
    ],
    # ------------------------------------------------------------------ Security
    "SEC-01": [
        "test_security.py::test_plain_http_is_redirected_to_tls",
    ],
    "SEC-02": [
        "test_security.py::test_security_headers_are_present_on_api_responses",
    ],
    "SEC-03": [
        "test_security.py::test_passwords_are_stored_as_argon2_hashes",
        "test_user_account.py::test_password_hash_round_trip",
    ],
    "SEC-04": [
        "test_security.py::test_token_issued_before_a_password_change_is_rejected",
    ],
    "SEC-05": [
        "test_security.py::test_role_is_read_from_the_database_not_the_token",
    ],
    "SEC-06": [
        "test_security.py::test_injection_attempts_are_rejected_as_invalid_ids",
    ],
    "SEC-07": [
        "test_security.py::test_rate_limiter_keys_on_the_cloudflare_visitor_ip",
    ],
    # ---------------------------------------------------------------- Deployment
    "DEP-01": [
        "test_deployment.py::test_backend_pipeline_builds_the_image_and_migrates",
    ],
    "DEP-02": [
        "test_deployment.py::test_portal_pipeline_builds_with_the_api_url_and_publishes_pages",
    ],
    "DEP-03": [
        "test_deployment.py::test_cors_preflight_allows_the_portal_origin",
    ],
    "DEP-04": [
        "test_deployment.py::test_release_runs_before_the_new_container_serves_and_health_passes",
    ],
    "DEP-05": [
        "test_deployment.py::test_branch_checks_gate_the_merge",
    ],
}

# Rows added to the document because the suite exercises scenarios the first
# draft of the log sheet did not list. Same tuple shape as
# docs/it411/it411_content.py TEST_CASES.
EXTRA_CASES: list[tuple[str, str, str, str, str, str, str]] = [
    ("UA-11", "User Account", "Functional", "Read a profile", "Open a profile by id",
     "GET /users/{uuid} with and without a token",
     "401 anonymous; 404 for a missing id; 200 with id, name and email only (no hash)"),
    ("UA-12", "User Account", "Functional", "Delete an account", "Admin deletes their own account",
     "DELETE /auth/users/{own-id}", "400 \"You cannot delete your own account\"; row kept"),

    ("EM-05", "Email Service", "Integration", "SMTP transport", "Send any message",
     "send_email() through SMTP_SSL port 465 with login",
     "One TLS connection, authenticated, one message with the right To/Subject"),
    ("EM-06", "Email Service", "Integration", "Mail server timeout", "SMTP host never answers",
     "SMTP_TIMEOUT_SECONDS",
     "A bounded timeout (≤ 30 s) so a dead mail server cannot pin a worker thread"),

    ("DB-06", "Database", "Integration", "Data constraints", "Inspect unique rules",
     "users.email duplicates; ux_reports_client_report_id",
     "No duplicate e-mails; a UNIQUE index on client_report_id exists"),

    ("RP-13", "Reports", "Functional", "Read a report", "Open a report or a user's history",
     "GET /reports/{uuid}; GET /reports/user/{uuid}",
     "404 for an unknown id; 401 for a history request without a token"),
    ("RP-14", "Reports", "Functional", "Submit validation", "Malformed submit fields",
     "client_report_id=ABC, 2001-char description, area_id=abc",
     "400 naming the offending field; nothing is stored"),

    ("DT-08", "Detections", "Functional", "Read the detection log", "Page through detections",
     "GET /detections/?limit=5", "Envelope with items/total/limit/offset/pages; limit 1..1000 enforced"),
    ("DT-09", "Detections", "Functional", "Filter and search", "Filter by class, search with a typo",
     "?waste_type=plastic, ?q=plastik", "Only matching rows; a one-letter typo still finds plastic"),
    ("DT-10", "Detections", "Functional", "Detection detail and deletion", "Open or delete a detection",
     "GET/DELETE /detections/{uuid}", "400 malformed id, 404 unknown; 401 anonymous, 403 non-admin"),

    ("FA-07", "Flights", "Functional", "Flight detail", "Reload a flight result page",
     "GET /flights/{uuid}", "400 malformed id, 404 unknown, 200 with images and detection stats"),

    ("AR-06", "Areas", "Integration", "Mobile area parity", "Compare app and portal areas",
     "GET /mobile/map/areas vs GET /areas/", "Same area ids and the same boundary fields"),

    ("MP-11", "Map/Hexbins", "Integration", "Drawer and mobile tiles", "Open a cell or the mobile tile list",
     "images/batch, /mobile/map/areas/{id}/tiles, collection",
     "200 with pins/tiles; malformed ids 400; pipeline failures opaque 500"),

    ("LG-05", "Logs", "Integration", "Trash-log rollup", "Run the log aggregation",
     "update_trash_logs() for a new and an existing group",
     "New row inserted or existing row updated in place; exactly one commit"),

    ("APP-08", "Mobile App", "System", "App packaging", "Check the release manifest",
     "pubspec.yaml and AndroidManifest.xml",
     "Required plugins declared; internet, camera and location permissions present"),

    ("WEB-07", "Web Portal", "System", "Portal to API origin", "Browser call from the portal origin",
     "GET /reports/ with Origin https://trashvision.pages.dev",
     "200 with Access-Control-Allow-Origin echoing the published portal"),

    ("DEP-05", "Deployment", "Integration", "Branch checks", "Open a pull request",
     ".github/workflows/branch-checks.yml",
     "Env-file guard, backend import, upload contract test and portal build all run"),
]


def case_ids_for(nodeid: str) -> list[str]:
    """Every docx test-case id a pytest nodeid exercises.

    A few checks serve two rows on purpose (the text-only report proves both
    the submit and the no-photo case), so a test may map to several ids.
    Accepts the full nodeid or the short ``file.py::test_name`` form.
    """
    short = nodeid.split("/")[-1]
    return [case_id for case_id, tests in CASE_TO_TESTS.items() if short in tests]


def case_id_for(nodeid: str) -> str | None:
    """Primary docx test-case id for a pytest nodeid (None when unmapped)."""
    ids = case_ids_for(nodeid)
    return ids[0] if ids else None
