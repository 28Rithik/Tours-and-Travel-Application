from django.urls import path
from .views import (
    women_safety_studio_view,
    api_simulate_ivr_call,
    api_ivr_dtmf_webhook,
    api_verify_boarding_otp,
    bulk_roster_import_view,
    sample_roster_csv_download,
    employee_mobile_web_pass_view,
    esg_scorecard_dashboard_view,
    client_portal_login_view,
    client_portal_logout_view,
    client_portal_index_view,
    client_transparency_portal_view,
    api_client_portal_live_fleet,
    api_client_roster_add,
    api_client_roster_swap,
    api_client_roster_import_csv,
    client_roster_export_csv,
    api_client_dispute_sla_penalty,
    client_invoice_pdf_view,
    client_esg_certificate_view,
    roster_dispatcher_studio_view,
    api_execute_roster_dispatch,
    parent_live_bus_tracking_view,
    api_commute_live_bus_telematics,
    sla_penalty_studio_view,
    api_waive_sla_penalty,
    api_driver_pre_shift_safety_gate,
    api_optimize_commute_clusters,
    api_commit_commute_clusters,
    api_commute_cluster_stats,
    api_switch_corporate_role,
    api_unmask_commuter_pii,
    api_sso_domain_lookup,
    client_sso_initiate_view,
    client_sso_callback_view,
    client_branded_login_view,
    contracts_studio_view,
    transport_command_center_view,
    incident_command_center_view,
    lost_and_found_studio_view,
    api_commute_command_center_stats,
    api_incident_find_recovery_vehicles,
    api_incident_dispatch_recovery,
    api_commute_silent_sos,
    api_seat_marketplace_release,
    api_lost_and_found_update,
    employee_mobility_hub_view,
    dispatch_brain_studio_view,
    api_dispatch_brain_matrix,
    api_dispatch_brain_auto_optimize,
    api_dispatch_brain_swap,
    api_dispatch_brain_broadcast,
    safety_incident_desk_view,
    night_escort_governance_view,
    api_safety_trigger_sos,
    api_safety_dispatch_rescue,
    api_safety_escalate_incident,
    api_safety_night_escort_signoff,
    api_safety_resolve_incident,
    api_safety_geofence_check,
    api_safety_metrics,
    school_bus_safety_desk_view,
    api_school_safety_dashboard,
    api_school_rfid_tap,
    api_school_verify_compliance,
    api_school_speed_check,
    api_school_enroll_student,
    parent_guardian_portal_index_view,
    parent_guardian_live_view,
    api_parent_guardian_telematics,
)

app_name = 'fleet_commute'

urlpatterns = [
    # Contracts, Routes & Shifts Studio
    path('contracts/', contracts_studio_view, name='contracts_studio'),
    # Phase 1: Women Safety & Outbound IVR Simulator
    path('women-safety/', women_safety_studio_view, name='women_safety_studio'),
    path('api/ivr/simulate-call/', api_simulate_ivr_call, name='api_simulate_ivr_call'),
    path('api/ivr/webhook/', api_ivr_dtmf_webhook, name='api_ivr_dtmf_webhook'),

    # Phase 2: Passenger OTP Boarding
    path('api/verify-boarding-otp/', api_verify_boarding_otp, name='api_verify_boarding_otp'),

    # Phase 3: Bulk Corporate CSV Roster Importer
    path('bulk-import/', bulk_roster_import_view, name='bulk_roster_import'),
    path('bulk-import/sample-csv/', sample_roster_csv_download, name='sample_roster_csv_download'),

    # Phase 4: Employee Commute Mobile Web Pass
    path('pass/<str:pass_token>/', employee_mobile_web_pass_view, name='employee_mobile_web_pass'),

    # Phase 5: ESG Sustainability & Driver Behavior Scorecard
    path('esg-scorecard/', esg_scorecard_dashboard_view, name='esg_scorecard'),

    # Phase 6: Corporate Client Transparency & Compliance Portal
    path('client-portal/login/', client_portal_login_view, name='client_portal_login'),
    path('client-portal/logout/', client_portal_logout_view, name='client_portal_logout'),
    path('client-portal/', client_portal_index_view, name='client_portal_index'),
    path('client-portal/<int:contract_id>/', client_transparency_portal_view, name='client_transparency_portal'),
    path('client-portal/<int:contract_id>/api/live-fleet/', api_client_portal_live_fleet, name='api_client_portal_live_fleet'),
    path('client-portal/<int:contract_id>/roster/add/', api_client_roster_add, name='api_client_roster_add'),
    path('client-portal/<int:contract_id>/roster/swap-shift/', api_client_roster_swap, name='api_client_roster_swap'),
    path('client-portal/<int:contract_id>/roster/import-csv/', api_client_roster_import_csv, name='api_client_roster_import_csv'),
    path('client-portal/<int:contract_id>/roster/export-csv/', client_roster_export_csv, name='client_roster_export_csv'),
    path('client-portal/<int:contract_id>/sla/dispute/', api_client_dispute_sla_penalty, name='api_client_dispute_sla_penalty'),
    path('client-portal/<int:contract_id>/invoice/<int:invoice_id>/', client_invoice_pdf_view, name='client_invoice_pdf'),
    path('client-portal/<int:contract_id>/esg/certificate/', client_esg_certificate_view, name='client_esg_certificate'),
    path('client-portal/<int:contract_id>/api/switch-role/', api_switch_corporate_role, name='api_switch_corporate_role'),
    path('client-portal/<int:contract_id>/api/unmask-commuter/', api_unmask_commuter_pii, name='api_unmask_commuter_pii'),

    # Phase 3: Enterprise SSO & White-Label Subdomains
    path('client-portal/api/sso/lookup-domain/', api_sso_domain_lookup, name='api_sso_domain_lookup'),
    path('client-portal/sso/<slug:brand_slug>/login/', client_sso_initiate_view, name='client_sso_initiate'),
    path('client-portal/sso/<slug:brand_slug>/callback/', client_sso_callback_view, name='client_sso_callback'),
    path('client-portal/brand/<slug:brand_slug>/', client_branded_login_view, name='client_branded_login'),

    # Phase 7: Automated Batch Daily Roster Dispatcher (300+ Vehicles Scale)
    path('roster-dispatcher/', roster_dispatcher_studio_view, name='roster_dispatcher_studio'),
    path('roster-studio/', roster_dispatcher_studio_view, name='roster_dispatcher_studio_alias_1'),
    path('roster/studio/', roster_dispatcher_studio_view, name='roster_dispatcher_studio_alias_2'),
    path('roster/', roster_dispatcher_studio_view, name='roster_dispatcher_studio_alias_3'),
    path('api/roster-dispatcher/generate/', api_execute_roster_dispatch, name='api_execute_roster_dispatch'),

    # Phase 8: Parent & Employee Real-Time Live Bus Tracking Portal & Telematics API
    path('track/<str:pass_token>/', parent_live_bus_tracking_view, name='parent_live_bus_tracking'),
    path('api/track/<str:pass_token>/live/', api_commute_live_bus_telematics, name='api_commute_live_bus_telematics'),

    # Phase 9: Corporate SLA Performance & Penalty Deductions Studio
    path('sla-penalties/', sla_penalty_studio_view, name='sla_penalty_studio'),
    path('api/sla-penalties/waive/', api_waive_sla_penalty, name='api_waive_sla_penalty'),

    # Phase 10: Driver Pre-Shift "Fit-to-Drive" & Sobriety Breathalyzer Gate
    path('api/driver/pre-shift-safety/', api_driver_pre_shift_safety_gate, name='api_driver_pre_shift_safety_gate'),

    # Phase 10: Corporate Commute Roster Optimization & Route Clustering Engine
    path('api/clusters/optimize/', api_optimize_commute_clusters, name='api_optimize_commute_clusters'),
    path('api/clusters/commit/', api_commit_commute_clusters, name='api_commit_commute_clusters'),
    path('api/clusters/stats/', api_commute_cluster_stats, name='api_commute_cluster_stats'),

    # Enterprise ETS Next-Gen Differentiators: Command Center, Incidents, Lost & Found
    path('command-center/', transport_command_center_view, name='transport_command_center'),
    path('incidents/', incident_command_center_view, name='incident_command_center'),
    path('lost-and-found/', lost_and_found_studio_view, name='lost_and_found_studio'),
    path('api/command-center/stats/', api_commute_command_center_stats, name='api_commute_command_center_stats'),
    path('api/incidents/<int:incident_id>/recovery-vehicles/', api_incident_find_recovery_vehicles, name='api_incident_find_recovery_vehicles'),
    path('api/incidents/<int:incident_id>/dispatch-recovery/', api_incident_dispatch_recovery, name='api_incident_dispatch_recovery'),
    path('api/silent-sos/', api_commute_silent_sos, name='api_commute_silent_sos'),
    path('api/seat-marketplace/release/', api_seat_marketplace_release, name='api_seat_marketplace_release'),
    path('api/lost-and-found/<int:item_id>/update/', api_lost_and_found_update, name='api_lost_and_found_update'),

    # Domain 1: Corporate Employee Mobility Experience Hub
    path('employee/', employee_mobility_hub_view, name='employee_mobility_hub'),
    path('employee/my-commute/', employee_mobility_hub_view, name='commuter_my_commute'),

    # Domain 5: Trip Planning & Commute Shift Engine (The Dispatch Brain)
    path('dispatch-brain/', dispatch_brain_studio_view, name='dispatch_brain_studio'),
    path('planning/', dispatch_brain_studio_view, name='dispatch_planning_studio'),
    path('api/dispatch-brain/matrix/', api_dispatch_brain_matrix, name='api_dispatch_brain_matrix'),
    path('api/dispatch-brain/auto-optimize/', api_dispatch_brain_auto_optimize, name='api_dispatch_brain_auto_optimize'),
    path('api/dispatch-brain/swap/', api_dispatch_brain_swap, name='api_dispatch_brain_swap'),
    path('api/dispatch-brain/broadcast/', api_dispatch_brain_broadcast, name='api_dispatch_brain_broadcast'),

    # Domain 7: Safety, SOS & Incident Response Desk
    path('safety/', safety_incident_desk_view, name='safety_incident_desk'),
    path('safety/incidents/', safety_incident_desk_view, name='safety_incidents_alias'),
    path('safety/night-escort/', night_escort_governance_view, name='night_escort_governance'),
    path('api/safety/sos/trigger/', api_safety_trigger_sos, name='api_safety_trigger_sos'),
    path('api/safety/rescue/dispatch/', api_safety_dispatch_rescue, name='api_safety_dispatch_rescue'),
    path('api/safety/incident/escalate/', api_safety_escalate_incident, name='api_safety_escalate_incident'),
    path('api/safety/night-escort/signoff/', api_safety_night_escort_signoff, name='api_safety_night_escort_signoff'),
    path('api/safety/incident/resolve/', api_safety_resolve_incident, name='api_safety_resolve_incident'),
    path('api/safety/geofence/check/', api_safety_geofence_check, name='api_safety_geofence_check'),
    path('api/safety/metrics/', api_safety_metrics, name='api_safety_metrics'),

    # Domain 10: Institutional School & College Bus Safety + Parent Guardian Portal
    path('school-safety/', school_bus_safety_desk_view, name='school_bus_safety_desk'),
    path('api/school-safety/dashboard/', api_school_safety_dashboard, name='api_school_safety_dashboard'),
    path('api/school-safety/rfid-tap/', api_school_rfid_tap, name='api_school_rfid_tap'),
    path('api/school-safety/verify-compliance/', api_school_verify_compliance, name='api_school_verify_compliance'),
    path('api/school-safety/speed-check/', api_school_speed_check, name='api_school_speed_check'),
    path('api/school-safety/enroll-student/', api_school_enroll_student, name='api_school_enroll_student'),
    path('parent-portal/', parent_guardian_portal_index_view, name='parent_guardian_portal_index'),
    path('parent-portal/<str:pass_token>/', parent_guardian_live_view, name='parent_guardian_live'),
    path('api/parent-portal/<str:pass_token>/telematics/', api_parent_guardian_telematics, name='api_parent_guardian_telematics'),
]
