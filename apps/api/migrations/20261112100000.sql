-- Per-hole restriction for tournament scorer permissions.
-- Orthogonal to scope_type (which players): each permission row may carry a set
-- of holes it is limited to. An empty set means all holes (back-compatible).
CREATE TABLE "tournament_scorer_permission_holes" (
  "id" uuid NOT NULL DEFAULT gen_random_uuid(),
  "permission_id" uuid NOT NULL,
  "hole_number" smallint NOT NULL,
  "created_at" timestamptz NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY ("id"),
  CONSTRAINT "tournament_scorer_permission_holes_permission_id_fkey" FOREIGN KEY ("permission_id") REFERENCES "tournament_scorer_permissions" ("id") ON UPDATE NO ACTION ON DELETE CASCADE,
  CONSTRAINT "scorer_permission_hole_range_check" CHECK (hole_number BETWEEN 1 AND 18),
  CONSTRAINT "tournament_scorer_permission_holes_perm_hole_key" UNIQUE ("permission_id", "hole_number")
);
CREATE INDEX "idx_tournament_scorer_permission_holes_permission" ON "tournament_scorer_permission_holes" ("permission_id");
