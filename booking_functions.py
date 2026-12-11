from datetime import datetime
from zoneinfo import ZoneInfo
from psycopg2 import errors
from database import get_connection

IST = ZoneInfo("Asia/Kolkata")

def _parse_dt(value):
    """Accept ISO datetime strings. Naive values are interpreted as IST."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt

def _validate_period(start_time, end_time):
    start = _parse_dt(start_time)
    end = _parse_dt(end_time)
    if end <= start:
        raise ValueError("End time must be later than start time.")
    if start <= datetime.now(IST):
        raise ValueError("The booking must start in the future.")
    return start, end

def check_availability(equipment_name, start_time, end_time):
    start, end = _validate_period(start_time, end_time)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT equipment_id, equipment_name, quantity, status
                FROM equipment
                WHERE lower(equipment_name)=lower(%s)
            """, (equipment_name.strip(),))
            equipment = cur.fetchone()
            if not equipment:
                return {"success": False, "message": f"Equipment '{equipment_name}' was not found."}
            if equipment["status"] != "Active":
                return {"success": False, "message": "This equipment is currently inactive."}

            cur.execute("""
                SELECT COUNT(DISTINCT equipment_unit) AS occupied_units
                FROM reservations
                WHERE equipment_id=%s AND status='Confirmed'
                  AND start_time < %s AND end_time > %s
            """, (equipment["equipment_id"], end, start))
            occupied = cur.fetchone()["occupied_units"]
            available = max(0, equipment["quantity"] - occupied)
            return {
                "success": True,
                "equipment": equipment["equipment_name"],
                "quantity": equipment["quantity"],
                "available_units": available,
                "start_time": start.isoformat(),
                "end_time": end.isoformat(),
                "available": available > 0,
                "message": f"{available} of {equipment['quantity']} units are available."
            }

def create_booking(user_name, equipment_name, start_time, end_time):
    start, end = _validate_period(start_time, end_time)
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT equipment_id, equipment_name, quantity, status
                    FROM equipment WHERE lower(equipment_name)=lower(%s)
                    FOR UPDATE
                """, (equipment_name.strip(),))
                equipment = cur.fetchone()
                if not equipment:
                    return {"success": False, "message": "Equipment not found."}
                if equipment["status"] != "Active":
                    return {"success": False, "message": "Equipment is inactive."}

                # Find the first physical unit that has no overlapping confirmed reservation.
                cur.execute("""
                    SELECT unit_no
                    FROM generate_series(1, %s) AS unit_no
                    WHERE NOT EXISTS (
                      SELECT 1 FROM reservations r
                      WHERE r.equipment_id=%s
                        AND r.equipment_unit=unit_no
                        AND r.status='Confirmed'
                        AND r.start_time < %s AND r.end_time > %s
                    )
                    ORDER BY unit_no
                    LIMIT 1
                """, (equipment["quantity"], equipment["equipment_id"], end, start))
                free_unit = cur.fetchone()
                if not free_unit:
                    return {"success": False, "message": "Sorry, no units are available for that time."}

                unit_no = free_unit["unit_no"]
                cur.execute("""
                    INSERT INTO reservations
                      (user_name, equipment_id, equipment_unit, start_time, end_time, status)
                    VALUES (%s,%s,%s,%s,%s,'Confirmed')
                    RETURNING booking_id
                """, (user_name, equipment["equipment_id"], unit_no, start, end))
                booking_id = cur.fetchone()["booking_id"]
                conn.commit()
                return {
                    "success": True,
                    "booking_id": booking_id,
                    "equipment": equipment["equipment_name"],
                    "equipment_unit": unit_no,
                    "start_time": start.isoformat(),
                    "end_time": end.isoformat(),
                    "status": "Confirmed",
                    "message": f"Reservation BK{booking_id} confirmed."
                }
    except errors.ExclusionViolation:
        return {"success": False, "message": "That equipment unit was just booked by another user. Please try again."}

def get_bookings(user_name):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.booking_id, e.equipment_name, r.equipment_unit,
                       r.start_time, r.end_time, r.status
                FROM reservations r JOIN equipment e USING (equipment_id)
                WHERE lower(r.user_name)=lower(%s)
                ORDER BY r.start_time DESC
            """, (user_name,))
            rows = cur.fetchall()
            return {"success": True, "bookings": [
                {**dict(row), "booking_id": f"BK{row['booking_id']}",
                 "start_time": row["start_time"].isoformat(),
                 "end_time": row["end_time"].isoformat()}
                for row in rows
            ]}

def modify_booking(user_name, booking_id, new_start_time, new_end_time):
    start, end = _validate_period(new_start_time, new_end_time)
    numeric_id = int(str(booking_id).upper().replace("BK", ""))
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT booking_id, equipment_id, equipment_unit
                    FROM reservations
                    WHERE booking_id=%s AND lower(user_name)=lower(%s)
                      AND status='Confirmed'
                    FOR UPDATE
                """, (numeric_id, user_name))
                booking = cur.fetchone()
                if not booking:
                    return {"success": False, "message": "Active booking not found for your account."}

                cur.execute("""
                    SELECT 1 FROM reservations
                    WHERE equipment_id=%s AND equipment_unit=%s
                      AND booking_id<>%s AND status='Confirmed'
                      AND start_time < %s AND end_time > %s
                    LIMIT 1
                """, (booking["equipment_id"], booking["equipment_unit"], numeric_id, end, start))
                if cur.fetchone():
                    return {"success": False, "message": "The new time overlaps another reservation. Choose a different time."}

                cur.execute("""
                    UPDATE reservations SET start_time=%s, end_time=%s
                    WHERE booking_id=%s
                    RETURNING booking_id
                """, (start, end, numeric_id))
                conn.commit()
                return {"success": True, "booking_id": f"BK{numeric_id}",
                        "start_time": start.isoformat(), "end_time": end.isoformat(),
                        "message": f"Booking BK{numeric_id} has been updated."}
    except errors.ExclusionViolation:
        return {"success": False, "message": "The requested time was booked concurrently. Please try another time."}

def cancel_booking(user_name, booking_id):
    numeric_id = int(str(booking_id).upper().replace("BK", ""))
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE reservations SET status='Cancelled'
                WHERE booking_id=%s AND lower(user_name)=lower(%s)
                  AND status='Confirmed'
                RETURNING booking_id
            """, (numeric_id, user_name))
            row = cur.fetchone()
            if not row:
                return {"success": False, "message": "Active booking not found for your account."}
            conn.commit()
            return {"success": True, "booking_id": f"BK{numeric_id}",
                    "message": f"Booking BK{numeric_id} has been cancelled."}
