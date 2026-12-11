CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE IF NOT EXISTS equipment (
    equipment_id SERIAL PRIMARY KEY,
    equipment_name VARCHAR(100) NOT NULL UNIQUE,
    category VARCHAR(100),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'Active'
        CHECK (status IN ('Active','Inactive')),
    description TEXT
);

CREATE TABLE IF NOT EXISTS reservations (
    booking_id BIGSERIAL PRIMARY KEY,
    user_name VARCHAR(100) NOT NULL,
    equipment_id INTEGER NOT NULL REFERENCES equipment(equipment_id),
    equipment_unit INTEGER NOT NULL CHECK (equipment_unit > 0),
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'Confirmed'
        CHECK (status IN ('Confirmed','Cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_time > start_time)
);

ALTER TABLE reservations
ADD CONSTRAINT no_overlapping_unit_bookings
EXCLUDE USING gist (
    equipment_id WITH =,
    equipment_unit WITH =,
    tstzrange(start_time, end_time, '[)') WITH &&
)
WHERE (status = 'Confirmed');

INSERT INTO equipment (equipment_name, category, quantity, description)
VALUES
('Laptop', 'Electronics', 5, 'Dell business laptop'),
('Projector', 'Electronics', 2, 'HD projector'),
('Camera', 'Photography', 3, 'DSLR camera'),
('Arduino Kit', 'Robotics', 10, 'Arduino starter kit'),
('Microphone', 'Audio', 4, 'Wireless microphone')
ON CONFLICT (equipment_name) DO NOTHING;
