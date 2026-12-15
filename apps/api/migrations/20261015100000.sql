-- Tee time price bands: a slot can be women-only (Thursday Ladies' morning)
-- and carry the label of the settings band that priced it.
ALTER TABLE tee_times ADD COLUMN IF NOT EXISTS women_only BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE tee_times ADD COLUMN IF NOT EXISTS band_label VARCHAR(60);

UPDATE tee_times
SET women_only = true,
    band_label = 'Ladies'' morning',
    updated_at = CURRENT_TIMESTAMP
WHERE tee_date >= CURRENT_DATE
  AND EXTRACT(DOW FROM tee_date) = 4
  AND tee_time BETWEEN TIME '05:30' AND TIME '12:50'
  AND is_manual_override IS NOT TRUE;
