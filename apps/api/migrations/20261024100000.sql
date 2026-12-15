-- Evening now starts at 16:00 (the tee sheet ends at 17:30, so an 18:00
-- start meant no tee time was ever "evening" and the app had no Evening tab).
UPDATE "tee_times"
SET "time_slot" = 'evening', "updated_at" = CURRENT_TIMESTAMP
WHERE "tee_time" >= TIME '16:00' AND "time_slot" = 'afternoon';
