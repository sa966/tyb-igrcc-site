import { APP_LINK_PATHS, IOS_APP_ID } from "@/lib/app-links";

/** iOS universal links. Served as JSON with no extension and no redirect. */
export function GET() {
  const body = {
    applinks: {
      apps: [],
      details: [
        {
          appIDs: [IOS_APP_ID],
          components: APP_LINK_PATHS.map((p) => ({ "/": p.component, comment: p.comment })),
          appID: IOS_APP_ID,
          paths: APP_LINK_PATHS.map((p) => p.aasa),
        },
      ],
    },
  };
  return Response.json(body, { headers: { "Cache-Control": "public, max-age=3600" } });
}
