import New from "../features/auth/activate";
import Legacy from "../features/auth-legacy/activate";
import { flagSwitch } from "../components/flag-switch";

/** Redesigned screen behind the "new_auth_screens" feature flag. */
export default flagSwitch("new_auth_screens", New, Legacy);
