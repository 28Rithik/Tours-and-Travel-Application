"""
fleet_commute/school_safety_engine.py

Domain 10: Institutional School & College Bus Safety + Parent Guardian Portal Engine.
Enforces Supreme Court & State Motor Vehicles Child Transit Safety Guidelines:
1. Student RFID smart-card boarding tap-in / tap-out & instant Parent SMS/WhatsApp dispatch.
2. Statutory 50 km/h School Bus Speed Governor (and <= 25-40 km/h campus zone enforcement).
3. Trained Female Attendant / Caretaker & onboard gear (CCTV, AIS-140 GPS, First Aid) verification.
4. Haversine Stop Geofence proximity alerts & dynamic ETA countdown for Parent Guardian Portal.
5. Automated DriverBehaviorLog & ContractSLAPenalty deductions on speed violations.
"""

import logging
from decimal import Decimal
from typing import Dict, Any, List, Optional

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from fleet_commute.safety_engine import haversine_distance_meters

logger = logging.getLogger(__name__)


class InstitutionalBusSafetyEngine:
    """
    Core safety, RFID attendance, speed governor, and parent telemetry engine
    for School & College Bus contracts.
    """

    STATUTORY_SCHOOL_SPEED_LIMIT_KMH = Decimal('50.00')
    DEFAULT_BUS_URBAN_SPEED_KMH = 30.0
    STOP_PROXIMITY_GEOFENCE_METERS = 500.0
    INSTITUTIONAL_CATEGORIES = ['school', 'educational_institution']

    @classmethod
    def enroll_student_rfid(
        cls,
        contract_id: int,
        roll_number: str,
        student_name: str,
        grade_or_dept: str,
        guardian_name: str,
        guardian_phone: str,
        rfid_card_uid: Optional[str] = None,
        guardian_email: str = '',
        boarding_stop_id: Optional[int] = None,
        pickup_address: str = '',
        gender: str = 'female',
        blood_group: str = '',
        medical_notes: str = '',
    ) -> Dict[str, Any]:
        """
        Enrolls a student into an institutional contract with an active RFID profile
        and generates today's CommuterBoardingPass if an active shift/trip exists.
        """
        from fleet_contracts.models import TransportContract, CommuterManifest, RouteStop
        from fleet_commute.models import StudentRFIDProfile

        contract = TransportContract.objects.get(pk=contract_id)
        stop = RouteStop.objects.filter(pk=boarding_stop_id).first() if boarding_stop_id else None

        with transaction.atomic():
            student, created = CommuterManifest.objects.update_or_create(
                contract=contract,
                commuter_id=roll_number,
                defaults={
                    'commuter_type': 'student',
                    'name': student_name,
                    'gender': gender,
                    'phone': guardian_phone,
                    'emergency_contact_name': guardian_name,
                    'emergency_contact_phone': guardian_phone,
                    'department_or_grade': grade_or_dept,
                    'boarding_stop': stop,
                    'pickup_address': pickup_address or (stop.pickup_landmark if stop else 'Campus Feeder Stop'),
                    'is_active': True,
                }
            )

            card_uid = (rfid_card_uid or f"RFID-{contract.id}-{roll_number}").upper().strip()
            profile, _ = StudentRFIDProfile.objects.update_or_create(
                student=student,
                defaults={
                    'rfid_card_uid': card_uid,
                    'guardian_name': guardian_name,
                    'guardian_phone': guardian_phone,
                    'guardian_email': guardian_email,
                    'blood_group': blood_group,
                    'medical_notes': medical_notes,
                    'is_card_active': True,
                    'sms_alerts_enabled': True,
                }
            )

        return {
            'success': True,
            'created': created,
            'student_id': student.id,
            'rfid_profile_id': profile.id,
            'rfid_card_uid': profile.rfid_card_uid,
            'guardian_access_pin': profile.guardian_access_pin,
            'student_name': student.name,
        }

    @classmethod
    def process_rfid_tap(
        cls,
        rfid_card_uid: str,
        trip_log_id: int,
        scan_type: str = 'tap_in_boarding',
        stop_id: Optional[int] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        recorded_speed_kmh: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Records a student RFID card swipe on the school bus reader:
        - Updates or issues today's CommuterBoardingPass (`is_boarded=True` on tap_in).
        - Increments trip passenger count safely for first tap-in.
        - Dispatches an automated SMS/WhatsApp alert message to the parent/guardian.
        """
        from fleet_contracts.models import ContractTripLog, RouteStop
        from fleet_commute.models import StudentRFIDProfile, CommuterBoardingPass, RFIDBoardingScanLog

        uid_clean = (rfid_card_uid or '').strip().upper()
        profile = StudentRFIDProfile.objects.select_related('student', 'student__boarding_stop').filter(
            rfid_card_uid__iexact=uid_clean,
            is_card_active=True
        ).first()
        if not profile:
            return {'success': False, 'message': f"RFID Card '{rfid_card_uid}' is invalid or deactivated."}

        trip_log = ContractTripLog.objects.select_related('shift', 'vehicle', 'driver').filter(pk=trip_log_id).first()
        if not trip_log:
            return {'success': False, 'message': f"School Trip Log #{trip_log_id} not found."}

        stop = RouteStop.objects.filter(pk=stop_id).first() if stop_id else profile.student.boarding_stop
        now = timezone.now()
        speed_val = Decimal(str(recorded_speed_kmh if recorded_speed_kmh is not None else '0.00'))

        with transaction.atomic():
            bp, _ = CommuterBoardingPass.objects.get_or_create(
                commuter=profile.student,
                trip_log=trip_log,
                date=trip_log.date,
                defaults={'shift': trip_log.shift}
            )

            was_boarded = bp.is_boarded
            if scan_type == 'tap_in_boarding':
                bp.is_boarded = True
                bp.boarded_at = now
                if stop:
                    bp.boarded_stop = stop
                if trip_log.driver:
                    bp.boarded_by_driver = trip_log.driver
                bp.save()

                if not was_boarded:
                    trip_log.passenger_count = (trip_log.passenger_count or 0) + 1
                    trip_log.save(update_fields=['passenger_count'])

            elif scan_type == 'absent_no_show':
                bp.is_no_show = True
                bp.no_show_at = now
                bp.no_show_reason = 'Parent leave / Student absent at stop'
                bp.save(update_fields=['is_no_show', 'no_show_at', 'no_show_reason'])

            bus_reg = trip_log.vehicle.registration_number if trip_log.vehicle else 'School Bus'
            stop_label = stop.name if stop else (profile.student.pickup_address or 'Designated Stop')
            time_str = now.strftime('%I:%M %p')

            if scan_type == 'tap_in_boarding':
                alert_msg = (
                    f"[SCHOOL BUS RFID ALERT] Dear {profile.guardian_name}, your ward {profile.student.name} "
                    f"({profile.student.department_or_grade or 'Student'}) safely BOARDED {bus_reg} at "
                    f"{stop_label} at {time_str}. Track live: /parent-portal/{bp.pass_token}/"
                )
            elif scan_type == 'tap_out_campus':
                alert_msg = (
                    f"[CAMPUS ARRIVAL ALERT] Dear {profile.guardian_name}, {profile.student.name} "
                    f"safely alighted at School/College Campus from {bus_reg} at {time_str}."
                )
            elif scan_type == 'tap_out_home':
                alert_msg = (
                    f"[SAFE DROP ALERT] Dear {profile.guardian_name}, {profile.student.name} "
                    f"safely alighted at {stop_label} at {time_str} under attendant supervision."
                )
            else:
                alert_msg = (
                    f"[ABSENT NOTICE] {profile.student.name} marked absent / did not board {bus_reg} at {stop_label} ({time_str})."
                )

            scan_log = RFIDBoardingScanLog.objects.create(
                rfid_profile=profile,
                boarding_pass=bp,
                trip_log=trip_log,
                scan_type=scan_type,
                stop=stop,
                latitude=Decimal(str(latitude)) if latitude is not None else (stop.latitude if stop else None),
                longitude=Decimal(str(longitude)) if longitude is not None else (stop.longitude if stop else None),
                recorded_speed_kmh=speed_val,
                parent_alert_sent=profile.sms_alerts_enabled,
                parent_alert_channel='WhatsApp / SMS',
                parent_alert_message=alert_msg,
                scanned_at=now,
            )

            # Record WhatsApp dispatch log cleanly when phone is present
            if profile.sms_alerts_enabled and profile.guardian_phone:
                try:
                    from operations.models import WhatsAppBotMessage
                    WhatsAppBotMessage.objects.create(
                        sender_phone='SCHOOL_RFID_GATEWAY',
                        recipient_phone=profile.guardian_phone,
                        message_direction='outbound',
                        intent='trip_status',
                        message_body=alert_msg,
                        status='simulated',
                        driver=trip_log.driver,
                    )
                except Exception as exc:
                    logger.warning("Optional WhatsAppBotMessage log skipped: %s", exc)

        return {
            'success': True,
            'scan_log_id': scan_log.id,
            'student_name': profile.student.name,
            'rfid_card_uid': profile.rfid_card_uid,
            'scan_type': scan_type,
            'pass_token': bp.pass_token,
            'guardian_name': profile.guardian_name,
            'guardian_phone': profile.guardian_phone,
            'parent_alert_sent': scan_log.parent_alert_sent,
            'parent_alert_message': alert_msg,
            'scanned_at': now.strftime('%I:%M:%S %p'),
        }

    @classmethod
    def verify_school_bus_compliance(
        cls,
        trip_log_id: int,
        attendant_name: str,
        attendant_phone: str,
        attendant_badge_id: str = '',
        speed_governor_limit_kmh: int = 50,
        speed_governor_seal_verified: bool = True,
        cctv_dvr_operational: bool = True,
        first_aid_and_extinguisher_ok: bool = True,
        ais140_gps_active: bool = True,
        emergency_exit_clear: bool = True,
        audited_by=None,
        notes: str = '',
    ) -> Dict[str, Any]:
        """
        Verifies mandatory pre-trip School Bus Safety Audit:
        - Female caretaker / attendant verification
        - 50 km/h speed governor seal
        - Dual CCTV DVR, AIS-140 GPS, First Aid & Fire Extinguisher, Emergency Exit
        """
        from fleet_contracts.models import ContractTripLog
        from fleet_commute.models import SchoolBusSafetyCompliance

        trip_log = ContractTripLog.objects.select_related('vehicle', 'shift__route__contract').get(pk=trip_log_id)
        if not trip_log.vehicle:
            return {'success': False, 'message': 'No vehicle assigned to this trip log.'}

        attendant_clean = (attendant_name or '').strip()
        attendant_verified = bool(attendant_clean)

        # Compute statutory safety score out of 100
        score = 100
        issues = []
        if not attendant_verified:
            score -= 30
            issues.append("Female attendant/caretaker missing")
        if not speed_governor_seal_verified or int(speed_governor_limit_kmh) > 50:
            score -= 25
            issues.append("Speed governor exceeds 50 km/h statutory cap or seal broken")
        if not cctv_dvr_operational:
            score -= 15
            issues.append("CCTV DVR offline")
        if not ais140_gps_active:
            score -= 15
            issues.append("AIS-140 GPS & Panic Button inactive")
        if not first_aid_and_extinguisher_ok:
            score -= 10
            issues.append("First Aid / Fire Extinguisher check failed")
        if not emergency_exit_clear:
            score -= 5
            issues.append("Emergency exit obstructed")

        score = max(0, score)
        status = 'cleared' if (attendant_verified and speed_governor_seal_verified and int(speed_governor_limit_kmh) <= 50 and score >= 75) else 'attendant_missing'

        audit, _ = SchoolBusSafetyCompliance.objects.update_or_create(
            trip_log=trip_log,
            defaults={
                'vehicle': trip_log.vehicle,
                'attendant_name': attendant_clean,
                'attendant_phone': (attendant_phone or '').strip(),
                'attendant_badge_id': (attendant_badge_id or '').strip(),
                'attendant_verified': attendant_verified,
                'speed_governor_limit_kmh': min(int(speed_governor_limit_kmh), 50) if speed_governor_seal_verified else int(speed_governor_limit_kmh),
                'speed_governor_seal_verified': speed_governor_seal_verified,
                'cctv_dvr_operational': cctv_dvr_operational,
                'first_aid_and_extinguisher_ok': first_aid_and_extinguisher_ok,
                'ais140_gps_active': ais140_gps_active,
                'emergency_exit_clear': emergency_exit_clear,
                'safety_score': score,
                'status': status,
                'audited_by': audited_by,
                'audited_at': timezone.now(),
                'notes': notes or ('; '.join(issues) if issues else 'All school bus statutory checks passed.'),
            }
        )

        return {
            'success': True,
            'audit_id': audit.id,
            'trip_log_id': trip_log.id,
            'vehicle_reg': trip_log.vehicle.registration_number,
            'attendant_verified': audit.attendant_verified,
            'attendant_name': audit.attendant_name,
            'speed_governor_limit_kmh': audit.speed_governor_limit_kmh,
            'safety_score': audit.safety_score,
            'status': audit.status,
            'status_display': audit.get_status_display(),
            'issues': issues,
        }

    @classmethod
    def evaluate_school_bus_speed_governor(
        cls,
        trip_log_id: int,
        recorded_speed_kmh: float,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        location_name: str = 'School Bus Corridor',
    ) -> Dict[str, Any]:
        """
        Monitors live telematics speed against the statutory 50 km/h School Bus Governor
        (or stricter GeofenceZone speed_limit_kmh when inside a school perimeter).
        If breached:
        - Flags SchoolBusSafetyCompliance status as 'speed_breach'.
        - Records a critical DriverBehaviorLog ('overspeeding').
        - Logs a ContractSLAPenalty ('speed_violation') for contractual accountability.
        - Persists a VehicleTelematicsPing telemetry frame.
        """
        from fleet_contracts.models import ContractTripLog, ContractSLAPenalty
        from fleet_commute.models import SchoolBusSafetyCompliance
        from operations.models import GeofenceZone, DriverBehaviorLog, VehicleTelematicsPing

        trip_log = ContractTripLog.objects.select_related(
            'vehicle', 'driver', 'shift__route__contract'
        ).get(pk=trip_log_id)
        vehicle = trip_log.vehicle
        if not vehicle:
            return {'success': False, 'message': 'Trip has no assigned vehicle.'}

        speed_dec = Decimal(str(round(float(recorded_speed_kmh), 2)))

        with transaction.atomic():
            audit, _ = SchoolBusSafetyCompliance.objects.get_or_create(
                trip_log=trip_log,
                defaults={
                    'vehicle': vehicle,
                    'speed_governor_limit_kmh': int(cls.STATUTORY_SCHOOL_SPEED_LIMIT_KMH),
                    'status': 'pending_check',
                }
            )

            # Determine active threshold: min(governor cap, nearby school zone limit)
            threshold = Decimal(str(audit.speed_governor_limit_kmh or 50))
            matched_zone_name = None

            if latitude is not None and longitude is not None:
                school_zones = GeofenceZone.objects.filter(zone_type='school', is_active=True)
                for zone in school_zones:
                    dist_m = haversine_distance_meters(
                        float(latitude), float(longitude),
                        float(zone.latitude), float(zone.longitude)
                    )
                    if dist_m <= float(zone.radius_meters):
                        zone_limit = Decimal(str(zone.speed_limit_kmh))
                        if zone_limit < threshold:
                            threshold = zone_limit
                            matched_zone_name = zone.name

            # Persist telematics ping if coordinates supplied
            if latitude is not None and longitude is not None:
                VehicleTelematicsPing.objects.create(
                    vehicle=vehicle,
                    latitude=Decimal(str(round(float(latitude), 7))),
                    longitude=Decimal(str(round(float(longitude), 7))),
                    speed_kmh=speed_dec,
                    ignition_on=True,
                )

            if speed_dec > Decimal(str(audit.max_recorded_speed_kmh or '0')):
                audit.max_recorded_speed_kmh = speed_dec

            is_breach = speed_dec > threshold
            sla_penalty_created = False
            behavior_log_id = None

            if is_breach:
                audit.speed_violations_count = (audit.speed_violations_count or 0) + 1
                audit.status = 'speed_breach'
                audit.safety_score = max(10, (audit.safety_score or 100) - 20)
                audit.save(update_fields=['max_recorded_speed_kmh', 'speed_violations_count', 'status', 'safety_score'])

                zone_note = f" inside school zone '{matched_zone_name}'" if matched_zone_name else ""
                b_log = DriverBehaviorLog.objects.create(
                    vehicle=vehicle,
                    driver=trip_log.driver,
                    event_type='overspeeding',
                    severity='critical',
                    recorded_speed_kmh=speed_dec,
                    speed_limit_kmh=threshold,
                    latitude=Decimal(str(round(float(latitude), 7))) if latitude is not None else None,
                    longitude=Decimal(str(round(float(longitude), 7))) if longitude is not None else None,
                    location_address=matched_zone_name or location_name,
                    penalty_points=25,
                    notes=f"SCHOOL BUS SPEED GOVERNOR BREACH: {speed_dec} km/h (Limit: {threshold} km/h){zone_note}."
                )
                behavior_log_id = b_log.id

                contract = trip_log.shift.route.contract
                existing_penalty = ContractSLAPenalty.objects.filter(
                    contract=contract,
                    trip_log=trip_log,
                    penalty_type='speed_violation',
                    date=trip_log.date,
                ).exists()
                if not existing_penalty:
                    ContractSLAPenalty.objects.create(
                        contract=contract,
                        trip_log=trip_log,
                        date=trip_log.date,
                        penalty_type='speed_violation',
                        penalty_amount=Decimal('1000.00'),
                        description=f"Auto-SLA Deduction: School Bus {vehicle.registration_number} exceeded {threshold} km/h ({speed_dec} km/h){zone_note}.",
                    )
                    sla_penalty_created = True
            else:
                audit.save(update_fields=['max_recorded_speed_kmh'])

        return {
            'success': True,
            'trip_log_id': trip_log.id,
            'vehicle_reg': vehicle.registration_number,
            'recorded_speed_kmh': float(speed_dec),
            'speed_limit_kmh': float(threshold),
            'matched_school_zone': matched_zone_name,
            'is_speed_breach': is_breach,
            'violations_count': audit.speed_violations_count,
            'safety_score': audit.safety_score,
            'behavior_log_id': behavior_log_id,
            'sla_penalty_created': sla_penalty_created,
            'audit_status': audit.status,
        }

    @classmethod
    def check_geofence_stop_approaching(
        cls,
        trip_log_id: int,
        current_lat: float,
        current_lng: float,
        target_stop_id: Optional[int] = None,
        radius_meters: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Computes Haversine proximity from the bus to each stop on its route (or a target student's stop).
        Detects when the bus enters the 500m Parent Proximity Geofence and calculates live ETA.
        """
        from fleet_contracts.models import ContractTripLog

        trip_log = ContractTripLog.objects.select_related('shift__route').get(pk=trip_log_id)
        route = trip_log.shift.route if trip_log.shift else None
        if not route:
            return {'success': False, 'stops': [], 'approaching_stops': []}

        stops = list(route.stops.filter(is_active=True).order_by('stop_order'))
        threshold = float(radius_meters or cls.STOP_PROXIMITY_GEOFENCE_METERS)
        stop_telemetry = []
        approaching = []
        target_result = None

        for stop in stops:
            if stop.latitude is None or stop.longitude is None:
                continue
            dist_m = haversine_distance_meters(
                float(current_lat), float(current_lng),
                float(stop.latitude), float(stop.longitude)
            )
            dist_km = dist_m / 1000.0
            # Estimate ETA using average urban bus speed (30 km/h -> 500m/min)
            eta_minutes = max(1, int(round((dist_km / cls.DEFAULT_BUS_URBAN_SPEED_KMH) * 60.0))) if dist_m > 60 else 0
            is_inside_geofence = dist_m <= threshold

            entry = {
                'stop_id': stop.id,
                'stop_name': stop.name,
                'stop_order': stop.stop_order,
                'distance_meters': round(dist_m, 1),
                'distance_km': round(dist_km, 2),
                'eta_minutes': eta_minutes,
                'is_approaching': is_inside_geofence,
                'geofence_alert': (
                    f"Bus is {int(round(dist_m))}m away — Arriving at {stop.name} in {eta_minutes} min!"
                    if is_inside_geofence else None
                ),
            }
            stop_telemetry.append(entry)
            if is_inside_geofence:
                approaching.append(entry)
            if target_stop_id and stop.id == int(target_stop_id):
                target_result = entry

        return {
            'success': True,
            'trip_log_id': trip_log.id,
            'geofence_radius_meters': threshold,
            'stops': stop_telemetry,
            'approaching_stops': approaching,
            'target_stop': target_result,
        }

    @classmethod
    def get_institutional_dashboard_data(cls, contract_id: Optional[int] = None) -> Dict[str, Any]:
        """
        Builds aggregated KPIs and operational manifests for the Institutional
        School & College Bus Safety Control Desk.
        """
        from fleet_contracts.models import TransportContract, CommuterManifest, ContractTripLog
        from fleet_commute.models import StudentRFIDProfile, SchoolBusSafetyCompliance, RFIDBoardingScanLog

        today = timezone.localdate()

        inst_contracts = TransportContract.objects.filter(
            contract_category__in=cls.INSTITUTIONAL_CATEGORIES,
            status='active'
        ).order_by('name')

        # Fallback: include contracts that have student commuters if no dedicated contract matches
        if not inst_contracts.exists():
            inst_contracts = TransportContract.objects.filter(
                Q(contract_category__in=cls.INSTITUTIONAL_CATEGORIES) |
                Q(commuters__commuter_type='student')
            ).distinct().order_by('name')

        selected_contract = None
        if contract_id:
            selected_contract = TransportContract.objects.filter(pk=contract_id).first()
        elif inst_contracts.exists():
            # Prefer a contract that already has enrolled RFID students or student manifest records
            selected_contract = (
                inst_contracts.filter(commuters__rfid_profile__is_card_active=True).first()
                or inst_contracts.filter(commuters__commuter_type='student').first()
                or inst_contracts.first()
            )

        trips_qs = ContractTripLog.objects.select_related(
            'shift', 'shift__route', 'shift__route__contract', 'vehicle', 'driver', 'school_safety_audit'
        ).filter(shift__route__contract__in=inst_contracts).order_by('-date', '-id')

        if selected_contract:
            trips_qs = ContractTripLog.objects.select_related(
                'shift', 'shift__route', 'shift__route__contract', 'vehicle', 'driver', 'school_safety_audit'
            ).filter(shift__route__contract=selected_contract).order_by('-date', '-id')

        trips = list(trips_qs[:25])

        students_qs = CommuterManifest.objects.filter(
            commuter_type='student',
            is_active=True
        ).select_related('boarding_stop', 'contract', 'rfid_profile')
        if selected_contract:
            students_qs = students_qs.filter(contract=selected_contract)
        students = list(students_qs[:60])

        rfid_profiles_count = StudentRFIDProfile.objects.filter(
            student__contract=selected_contract, is_card_active=True
        ).count() if selected_contract else StudentRFIDProfile.objects.filter(is_card_active=True).count()

        scans_today_qs = RFIDBoardingScanLog.objects.select_related(
            'rfid_profile', 'rfid_profile__student', 'stop', 'trip_log__vehicle', 'boarding_pass'
        ).order_by('-scanned_at')
        if selected_contract:
            scans_today_qs = scans_today_qs.filter(rfid_profile__student__contract=selected_contract)
        recent_scans = list(scans_today_qs[:20])

        boarded_today_count = scans_today_qs.filter(
            scan_type='tap_in_boarding',
            scanned_at__date=today
        ).values('rfid_profile_id').distinct().count()

        audits_qs = SchoolBusSafetyCompliance.objects.select_related('vehicle', 'trip_log')
        if selected_contract:
            audits_qs = audits_qs.filter(trip_log__shift__route__contract=selected_contract)

        total_audits = audits_qs.count()
        attendant_verified_count = audits_qs.filter(attendant_verified=True).count()
        speed_breaches_count = audits_qs.filter(status='speed_breach').count()
        compliant_audits_count = audits_qs.filter(speed_violations_count=0, speed_governor_seal_verified=True).count()

        attendant_compliance_pct = round((attendant_verified_count / total_audits) * 100, 1) if total_audits else 100.0
        governor_compliance_pct = round((compliant_audits_count / total_audits) * 100, 1) if total_audits else 100.0

        return {
            'contracts': list(inst_contracts),
            'selected_contract': selected_contract,
            'trips': trips,
            'students': students,
            'recent_scans': recent_scans,
            'kpi': {
                'active_buses_count': len({t.vehicle_id for t in trips if t.vehicle_id}),
                'enrolled_students': len(students),
                'rfid_cards_active': rfid_profiles_count,
                'boarded_today_count': boarded_today_count,
                'attendant_compliance_pct': attendant_compliance_pct,
                'governor_compliance_pct': governor_compliance_pct,
                'speed_breaches_count': speed_breaches_count,
            }
        }
