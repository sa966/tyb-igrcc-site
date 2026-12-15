# Guest golfer labelled as a member in a tee-time flight

A golfer whose profile said Guest Player could book a slot and appear as Member in the flight. The flight endpoint treated the presence of an account ID as proof of membership. A permanent membership number also survives the end of a subscription.

The flight endpoint now applies the shared active-membership check using the club date. The app labels active members, registered non-members, and invited guests separately. Historical booking prices continue to describe the rate that was charged.

The tee-time regression test covers a registered non-member with an old membership number, an active member, and a guest without an account. The database check also covered expired and future memberships.

When exposing a membership badge, ask what the person qualifies for on the relevant date. Account identity, membership standing, and the price already paid answer different questions.
