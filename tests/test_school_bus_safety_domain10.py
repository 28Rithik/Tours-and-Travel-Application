import json
from decimal import Decimal
from datetime import date, time, timedelta
from django.test import TestCase, Client as DjangoClient
from django.contrib.auth import get_user_model
from django.utils import timezone

from core.models import Client as CustomerClient, Vehicle, VehicleType, Driver, StaffProfile
from core.depot_scoping import DEPOT_CHENNAI
from fleet_contracts.models import (
    TransportContract, Route, RouteStop, Shift,
    CommuterManifest, ContractTripLog, ContractSLAPenalty
)
from fleet_commute.models import (
    CommuterBoardingPass, StudentRFIDProfile,
    SchoolBusSafetyCompliance, RFIDBoardingScanLog
)
from fleet_commute.school_safety_engine import InstitutionalBusSafetyEngine
from operations.models import GeofenceZone, DriverBehaviorLog, VehicleTelematicsPing, WhatsAppBotMessage

User = get_user_model()


class SchoolBusSafetyDomain10TestCase(TestCase):
    """
    Domain 10 Automated Verification Suite:
    Institutional School & College Bus Safety + Parent Guardian Portal.
    """

    def setUp(self):
        self.client = DjangoClient()
        self.staff_user = User.objects.create_user(
            username='school_safety_admin',
            email='safety@travelerp.com',
            password='Password123!',
            is_staff=True,
            is_superuser=False,
        )
        StaffProfile.objects.create(
            user=self.staff_user,
            role='b2b_corporate_lead',
            employee_id='SCH-ADMIN-01',
            branch=DEPOT_CHENNAI,
        )
        self.client.force_login(self.staff_user)

        self.customer = CustomerClient.objects.create(
            name='Delhi Public School Coimbatore',
            phone='9842200112',
            email='transport@dpscoimbatore.edu.in',
        )
        self.vtype = VehicleType.objects.create(name='BharatBenz 1017 School Bus', seating_capacity=49)
        self.bus = Vehicle.objects.create(
            registration_number='TN-38-SB-4040',
            brand='BharatBenz',
            model='1017 Yellow School Bus',
            vehicle_type=self.vtype,
            seating_capacity=49,
            status='available',
            current_km=34500,
            base_depot=DEPOT_CHENNAI,
        )
        self.driver = Driver.objects.create(
            name='Captain Balasubramanian R',
            driver_type='owned',
            phone='+919842211009',
            aadhar_number='445566778899',
            bank_account_number='1122334455',
            joining_date=date(2024, 6, 1),
            license_number='TN3820180009911',
            license_validity_tr=date(2028, 12, 31),
        )

        self.contract = TransportContract.objects.create(
            contract_category='school',
            name='DPS Campus Morning & Evening Shuttle 2026',
            customer=self.customer,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            billing_model='fixed_monthly',
            default_rate=Decimal('95000.00'),
            status='active',
        )
        self.route = Route.objects.create(
            contract=self.contract,
            name='Route S1 - RS Puram to Campus',
            origin='RS Puram',
            destination='DPS Campus',
            distance_km=Decimal('18.50'),
            is_active=True,
        )
        self.stop_1 = RouteStop.objects.create(
            route=self.route,
            stop_order=1,
            name='RS Puram Lawley Road',
            scheduled_offset_minutes=0,
            latitude=Decimal('11.010000'),
            longitude=Decimal('76.950000'),
            pickup_landmark='Opposite Post Office',
            is_active=True,
        )
        self.stop_2 = RouteStop.objects.create(
            route=self.route,
            stop_order=2,
            name='Race Course Junction',
            scheduled_offset_minutes=15,
            latitude=Decimal('11.000000'),
            longitude=Decimal('76.975000'),
            pickup_landmark='Near Cosmopolitan Club',
            is_active=True,
        )
        self.shift = Shift.objects.create(
            route=self.route,
            direction='pickup',
            shift_name='Morning School Arrival (07:30 AM)',
            timing=time(7, 30),
        )
        self.trip_log = ContractTripLog.objects.create(
            shift=self.shift,
            date=timezone.localdate(),
            vehicle=self.bus,
            driver=self.driver,
            status='en_route',
            passenger_count=0,
        )

        self.school_zone = GeofenceZone.objects.create(
            name='DPS Campus Perimeter',
            zone_type='school',
            latitude=Decimal('11.0300000'),
            longitude=Decimal('76.9900000'),
            radius_meters=500,
            speed_limit_kmh=25,
            is_active=True,
        )

    def test_01_enroll_student_rfid_profile(self):
        """Enrolling a student creates CommuterManifest + active StudentRFIDProfile + Guardian PIN."""
        res = InstitutionalBusSafetyEngine.enroll_student_rfid(
            contract_id=self.contract.id,
            roll_number='DPS-8A-012',
            student_name='Diya Nandakumar',
            grade_or_dept='Grade 8-A',
            guardian_name='Nandakumar V',
            guardian_phone='+919842299001',
            rfid_card_uid='RFID-DPS-8A-012',
            boarding_stop_id=self.stop_1.id,
            blood_group='B+',
        )
        self.assertTrue(res['success'])
        self.assertEqual(res['rfid_card_uid'], 'RFID-DPS-8A-012')
        self.assertEqual(len(res['guardian_access_pin']), 4)

        stu = CommuterManifest.objects.get(pk=res['student_id'])
        self.assertEqual(stu.commuter_type, 'student')
        self.assertEqual(stu.rfid_profile.guardian_name, 'Nandakumar V')

    def test_02_rfid_tap_in_and_out_dispatches_parent_sms(self):
        """RFID tap-in marks CommuterBoardingPass boarded, increments count once, and logs Parent SMS."""
        InstitutionalBusSafetyEngine.enroll_student_rfid(
            contract_id=self.contract.id,
            roll_number='DPS-6B-021',
            student_name='Aarav Krishna',
            grade_or_dept='Grade 6-B',
            guardian_name='Meenakshi Krishna',
            guardian_phone='+919842277665',
            rfid_card_uid='RFID-AARAV-021',
            boarding_stop_id=self.stop_1.id,
            gender='male',
        )

        # Tap-In at Boarding Stop
        tap_in = InstitutionalBusSafetyEngine.process_rfid_tap(
            rfid_card_uid='RFID-AARAV-021',
            trip_log_id=self.trip_log.id,
            scan_type='tap_in_boarding',
            stop_id=self.stop_1.id,
            recorded_speed_kmh=0.0,
        )
        self.assertTrue(tap_in['success'])
        self.assertTrue(tap_in['parent_alert_sent'])
        self.assertIn('BOARDED', tap_in['parent_alert_message'])

        self.trip_log.refresh_from_db()
        self.assertEqual(self.trip_log.passenger_count, 1)

        bp = CommuterBoardingPass.objects.get(pass_token=tap_in['pass_token'])
        self.assertTrue(bp.is_boarded)
        self.assertIsNotNone(bp.boarded_at)
        self.assertEqual(WhatsAppBotMessage.objects.filter(recipient_phone='+919842277665').count(), 1)

        # Duplicate Tap-In shouldn't double count passenger_count
        tap_dup = InstitutionalBusSafetyEngine.process_rfid_tap(
            rfid_card_uid='RFID-AARAV-021',
            trip_log_id=self.trip_log.id,
            scan_type='tap_in_boarding',
        )
        self.assertTrue(tap_dup['success'])
        self.trip_log.refresh_from_db()
        self.assertEqual(self.trip_log.passenger_count, 1)

        # Tap-Out at Campus
        tap_out = InstitutionalBusSafetyEngine.process_rfid_tap(
            rfid_card_uid='RFID-AARAV-021',
            trip_log_id=self.trip_log.id,
            scan_type='tap_out_campus',
        )
        self.assertTrue(tap_out['success'])
        self.assertIn('CAMPUS ARRIVAL ALERT', tap_out['parent_alert_message'])
        self.assertEqual(RFIDBoardingScanLog.objects.filter(trip_log=self.trip_log).count(), 3)

    def test_03_verify_school_bus_compliance_female_attendant(self):
        """Female caretaker & gear audit marks cleared at 100%, or flags missing caretaker."""
        res_ok = InstitutionalBusSafetyEngine.verify_school_bus_compliance(
            trip_log_id=self.trip_log.id,
            attendant_name='Smt. Lakshmi Priya',
            attendant_phone='+919842255112',
            attendant_badge_id='ATT-099',
            speed_governor_limit_kmh=50,
            audited_by=self.staff_user,
        )
        self.assertTrue(res_ok['success'])
        self.assertTrue(res_ok['attendant_verified'])
        self.assertEqual(res_ok['safety_score'], 100)
        self.assertEqual(res_ok['status'], 'cleared')

        res_bad = InstitutionalBusSafetyEngine.verify_school_bus_compliance(
            trip_log_id=self.trip_log.id,
            attendant_name='',
            attendant_phone='',
            cctv_dvr_operational=False,
        )
        self.assertTrue(res_bad['success'])
        self.assertFalse(res_bad['attendant_verified'])
        self.assertEqual(res_bad['status'], 'attendant_missing')
        self.assertEqual(res_bad['safety_score'], 55)

    def test_04_speed_governor_and_campus_zone_enforcement(self):
        """Enforces 50 km/h statutory limit and stricter 25 km/h campus geofence speed limit."""
        # Safe speed outside campus zone
        safe = InstitutionalBusSafetyEngine.evaluate_school_bus_speed_governor(
            trip_log_id=self.trip_log.id,
            recorded_speed_kmh=42.5,
            latitude=11.0100,
            longitude=76.9500,
        )
        self.assertFalse(safe['is_speed_breach'])
        self.assertFalse(safe['sla_penalty_created'])

        # Breach inside campus zone (25 km/h limit vs 34 km/h speed)
        campus_breach = InstitutionalBusSafetyEngine.evaluate_school_bus_speed_governor(
            trip_log_id=self.trip_log.id,
            recorded_speed_kmh=34.0,
            latitude=11.0301,
            longitude=76.9901,
        )
        self.assertTrue(campus_breach['is_speed_breach'])
        self.assertEqual(campus_breach['speed_limit_kmh'], 25.0)
        self.assertEqual(campus_breach['matched_school_zone'], 'DPS Campus Perimeter')
        self.assertTrue(campus_breach['sla_penalty_created'])

        # Verify DriverBehaviorLog & ContractSLAPenalty persisted
        self.assertTrue(DriverBehaviorLog.objects.filter(pk=campus_breach['behavior_log_id'], event_type='overspeeding').exists())
        self.assertEqual(ContractSLAPenalty.objects.filter(contract=self.contract, penalty_type='speed_violation').count(), 1)

        # Highway breach > 50 km/h outside campus zone
        hwy_breach = InstitutionalBusSafetyEngine.evaluate_school_bus_speed_governor(
            trip_log_id=self.trip_log.id,
            recorded_speed_kmh=61.0,
            latitude=11.0100,
            longitude=76.9500,
        )
        self.assertTrue(hwy_breach['is_speed_breach'])
        self.assertEqual(hwy_breach['speed_limit_kmh'], 50.0)
        self.assertEqual(hwy_breach['violations_count'], 2)

    def test_05_haversine_stop_geofence_approaching_eta(self):
        """Detects when school bus enters 500m stop proximity geofence and computes live ETA."""
        # Bus ~110m north of stop_1 (11.0100, 76.9500)
        near = InstitutionalBusSafetyEngine.check_geofence_stop_approaching(
            trip_log_id=self.trip_log.id,
            current_lat=11.0110,
            current_lng=76.9500,
            target_stop_id=self.stop_1.id,
        )
        self.assertTrue(near['success'])
        self.assertTrue(near['target_stop']['is_approaching'])
        self.assertLess(near['target_stop']['distance_meters'], 500.0)
        self.assertIsNotNone(near['target_stop']['geofence_alert'])

        # Bus far from stop_1 (3+ km away)
        far = InstitutionalBusSafetyEngine.check_geofence_stop_approaching(
            trip_log_id=self.trip_log.id,
            current_lat=11.0450,
            current_lng=76.9900,
            target_stop_id=self.stop_1.id,
        )
        self.assertFalse(far['target_stop']['is_approaching'])
        self.assertGreater(far['target_stop']['distance_meters'], 500.0)

    def test_06_parent_guardian_portal_pin_lookup_and_live_view(self):
        """Parents verify via Roll/RFID + 4-digit PIN and access live zero-login map + RFID status."""
        enroll = InstitutionalBusSafetyEngine.enroll_student_rfid(
            contract_id=self.contract.id,
            roll_number='DPS-5A-007',
            student_name='Shruti Menon',
            grade_or_dept='Grade 5-A',
            guardian_name='Rajesh Menon',
            guardian_phone='+919842212345',
            rfid_card_uid='RFID-SHRUTI-007',
            boarding_stop_id=self.stop_1.id,
        )
        pin = enroll['guardian_access_pin']

        InstitutionalBusSafetyEngine.verify_school_bus_compliance(
            trip_log_id=self.trip_log.id,
            attendant_name='Smt. Revathi Devi',
            attendant_phone='+919842200998',
        )
        tap = InstitutionalBusSafetyEngine.process_rfid_tap(
            rfid_card_uid='RFID-SHRUTI-007',
            trip_log_id=self.trip_log.id,
            scan_type='tap_in_boarding',
            stop_id=self.stop_1.id,
        )
        pass_token = tap['pass_token']

        # Anonymous parent client (zero Django staff login)
        anon_client = DjangoClient()
        res_lookup = anon_client.get('/parent-portal/')
        self.assertEqual(res_lookup.status_code, 200)

        # Wrong PIN
        res_bad_pin = anon_client.post('/parent-portal/', {
            'identifier': 'RFID-SHRUTI-007',
            'guardian_pin': '0000',
        })
        self.assertEqual(res_bad_pin.status_code, 200)
        self.assertContains(res_bad_pin, 'Invalid 4-digit Guardian Security PIN')

        # Valid PIN redirects to live tracker
        res_good_pin = anon_client.post('/parent-portal/', {
            'identifier': 'RFID-SHRUTI-007',
            'guardian_pin': pin,
        })
        self.assertEqual(res_good_pin.status_code, 302)
        self.assertIn(pass_token, res_good_pin.url)

        # Live Parent Portal Page
        VehicleTelematicsPing.objects.create(
            vehicle=self.bus,
            latitude=Decimal('11.0108000'),
            longitude=Decimal('76.9501000'),
            speed_kmh=Decimal('38.00'),
        )
        res_live = anon_client.get(f'/parent-portal/{pass_token}/')
        self.assertEqual(res_live.status_code, 200)
        self.assertContains(res_live, 'Shruti Menon')
        self.assertContains(res_live, 'RFID-SHRUTI-007')
        self.assertContains(res_live, 'Smt. Revathi Devi')
        self.assertContains(res_live, 'TN-38-SB-4040')

        # Live JSON Telematics API
        res_api = anon_client.get(f'/api/parent-portal/{pass_token}/telematics/')
        self.assertEqual(res_api.status_code, 200)
        payload = res_api.json()
        self.assertEqual(payload['status'], 'success')
        self.assertTrue(payload['is_speed_safe'])
        self.assertTrue(payload['attendant_verified'])
        self.assertEqual(payload['attendant_name'], 'Smt. Revathi Devi')
        self.assertTrue(payload['is_boarded'])
        self.assertTrue(payload['is_approaching_stop'])

    def test_07_school_bus_safety_desk_views_and_rest_apis(self):
        """Verifies Control Desk HTML view, RBAC enforcement, and all Domain 10 REST APIs."""
        res_desk = self.client.get('/school-safety/')
        self.assertEqual(res_desk.status_code, 200)
        self.assertContains(res_desk, 'Institutional School &amp; College Bus Safety Desk')
        self.assertContains(res_desk, 'TN-38-SB-4040')

        # Dashboard JSON API
        res_dash = self.client.get('/commute/api/school-safety/dashboard/')
        self.assertEqual(res_dash.status_code, 200)
        self.assertEqual(res_dash.json()['status'], 'success')

        # Enroll Student API
        res_enr = self.client.post(
            '/commute/api/school-safety/enroll-student/',
            data=json.dumps({
                'contract_id': self.contract.id,
                'roll_number': 'DPS-9C-099',
                'student_name': 'Vikram Aditya',
                'grade_or_dept': 'Grade 9-C',
                'guardian_name': 'Suresh Aditya',
                'guardian_phone': '+919842244556',
                'rfid_card_uid': 'RFID-VIKRAM-099',
                'gender': 'male',
            }),
            content_type='application/json',
        )
        self.assertEqual(res_enr.status_code, 200)
        self.assertTrue(res_enr.json()['success'])

        # Verify Compliance API
        res_comp = self.client.post(
            '/commute/api/school-safety/verify-compliance/',
            data=json.dumps({
                'trip_log_id': self.trip_log.id,
                'attendant_name': 'Smt. Malliga',
                'attendant_phone': '+919842288776',
                'attendant_badge_id': 'ATT-501',
            }),
            content_type='application/json',
        )
        self.assertEqual(res_comp.status_code, 200)
        self.assertTrue(res_comp.json()['attendant_verified'])

        # RFID Tap API
        res_tap = self.client.post(
            '/commute/api/school-safety/rfid-tap/',
            data=json.dumps({
                'rfid_card_uid': 'RFID-VIKRAM-099',
                'trip_log_id': self.trip_log.id,
                'scan_type': 'tap_in_boarding',
            }),
            content_type='application/json',
        )
        self.assertEqual(res_tap.status_code, 200)
        self.assertTrue(res_tap.json()['success'])

        # Speed Check API
        res_spd = self.client.post(
            '/commute/api/school-safety/speed-check/',
            data=json.dumps({
                'trip_log_id': self.trip_log.id,
                'recorded_speed_kmh': 56.0,
            }),
            content_type='application/json',
        )
        self.assertEqual(res_spd.status_code, 200)
        self.assertTrue(res_spd.json()['is_speed_breach'])

        # Unauthorized role check (driver shouldn't access control room school safety API)
        driver_user = User.objects.create_user(username='drv_unauth', password='Password123!', is_staff=True)
        StaffProfile.objects.create(user=driver_user, role='driver', employee_id='DRV-99', branch=DEPOT_CHENNAI)
        self.client.force_login(driver_user)
        res_forbidden = self.client.get('/school-safety/')
        self.assertEqual(res_forbidden.status_code, 403)
