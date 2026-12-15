import New from "../features/auth/login";
import Legacy from "../features/auth-legacy/login";
import { flagSwitch } from "../components/flag-switch";

/** Redesigned screen behind the "new_auth_screens" feature flag. */
export default flagSwitch("new_auth_screens", New, Legacy);
