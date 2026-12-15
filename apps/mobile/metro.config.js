// Metro config for the TYB monorepo: expose the whole workspace and resolve
// @tyb/* packages from src so edits hot-reload without rebuilding dist.
const { getDefaultConfig } = require("expo/metro-config");
const path = require("path");

const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, "../..");

const config = getDefaultConfig(projectRoot);

config.watchFolders = [workspaceRoot];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(workspaceRoot, "node_modules"),
];

// The whole workspace is watched (watchFolders above), which drags in the
// backend's root-owned DB/storage dirs (apps/api/data, apps/api/storage) —
// unwatchable without sudo and irrelevant to the JS bundle. Block them so
// Metro's file watcher doesn't die on EACCES trying to scan them.
config.resolver.blockList = new RegExp(
  `(${path.join("apps", "api", "data")}|${path.join("apps", "api", "storage")}|${path.join("apps", "api", ".envs")})`,
);

const tybPackages = ["ui-native", "tokens", "schema", "config", "api-client"];

config.resolver.resolveRequest = (context, moduleName, platform) => {
  const match = /^@tyb\/([a-z-]+)$/.exec(moduleName);
  if (match && tybPackages.includes(match[1])) {
    return context.resolveRequest(
      context,
      path.resolve(workspaceRoot, "packages", match[1], "src", "index.ts"),
      platform,
    );
  }
  return context.resolveRequest(context, moduleName, platform);
};

module.exports = config;
