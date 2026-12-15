-- Allow organisers to block scoring until a specific time.
ALTER TABLE tournaments ADD COLUMN IF NOT EXISTS scoring_opens_at TIMESTAMP WITH TIME ZONE;
