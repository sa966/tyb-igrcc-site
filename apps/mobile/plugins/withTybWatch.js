const path = require('path');
const fs = require('fs');
const {
  withPodfileProperties,
  withGradleProperties,
  withAndroidManifest,
  withAppBuildGradle,
  withProjectBuildGradle,
  withSettingsGradle,
  withXcodeProject,
  withDangerousMod,
} = require('@expo/config-plugins');

const WATCH_APP_NAME = 'TYB Watch';
// NOT ending in ".watchkitapp" — that's the legacy WatchKit 1.0 App ID
// suffix, and Apple's Developer Portal API refuses to register new App IDs
// using it (confirmed: "not available to team", even though the literal
// string was never previously registered by anyone).
const WATCH_BUNDLE_ID = 'com.tybigcc.aiq.watch';
// Relative to apps/mobile (the package root resolved as appRoot by
// expo-modules-autolinking on both platforms).
const PHONE_MODULE_DIR = 'modules/phone';

const WEAR_SOURCE_DIR = path.join(__dirname, '..', 'native', 'wear');
const WATCH_SOURCE_DIR = path.join(__dirname, '..', 'native', 'watch');

function withTybWatch(config) {
  config = withIosInlineModules(config);
  config = withAndroidInlineModules(config);
  config = withAndroidManifest(config, addWearableListener);
  config = withAppBuildGradle(config, addPhoneWearDeps);
  config = withProjectBuildGradle(config, addWearableDepsToExpoModule);
  config = withSettingsGradle(config, includeWearModule);
  config = withDangerousMod(config, ['android', copyWearModule]);
  config = withXcodeProject(config, addWatchOSTarget);
  return config;
}

// ---------------------------------------------------------------------------
// Inline module wiring: apps/mobile/modules/phone is the phone-side relay.
// ---------------------------------------------------------------------------

function withIosInlineModules(config) {
  return withPodfileProperties(config, (config) => {
    const props = config.modResults;
    const dirs = JSON.parse(props['expo.inlineModules.watchedDirectories'] || '[]');
    if (!dirs.includes(PHONE_MODULE_DIR)) dirs.push(PHONE_MODULE_DIR);
    props['expo.inlineModules.watchedDirectories'] = JSON.stringify(dirs);
    return config;
  });
}

function withAndroidInlineModules(config) {
  return withGradleProperties(config, (config) => {
    const props = config.modResults;
    const dirs = JSON.parse(
      (props.find((p) => p.type === 'property' && p.key === 'expo.inlineModules.watchedDirectories') || {})
        .value || '[]'
    );
    if (!dirs.includes(PHONE_MODULE_DIR)) dirs.push(PHONE_MODULE_DIR);
    const existing = props.find(
      (p) => p.type === 'property' && p.key === 'expo.inlineModules.watchedDirectories'
    );
    if (existing) {
      existing.value = JSON.stringify(dirs);
    } else {
      props.push({ type: 'property', key: 'expo.inlineModules.watchedDirectories', value: JSON.stringify(dirs) });
    }
    return config;
  });
}

// ---------------------------------------------------------------------------
// Phone app manifest: the WearableListenerService that wakes the phone app.
// ---------------------------------------------------------------------------

function addWearableListener(config) {
  const manifest = config.modResults;
  const app = manifest.manifest.application[0];
  if (!app) return config;

  const serviceName = 'io.tyb.watchrelay.TybWearableListenerService';
  const existing = (app.service || []).some(
    (s) => s.$ && s.$['android:name'] === serviceName
  );
  if (!existing) {
    app.service = app.service || [];
    app.service.push({
      $: { 'android:name': serviceName, 'android:exported': 'true' },
      'intent-filter': [
        {
          action: [{ $: { 'android:name': 'com.google.android.gms.wearable.BIND_LISTENER' } }],
        },
      ],
    });
  }

  const permissions = manifest.manifest['uses-permission'] || [];
  const wanted = [
    'android.permission.ACCESS_FINE_LOCATION',
    'android.permission.ACCESS_COARSE_LOCATION',
  ];
  for (const perm of wanted) {
    if (!permissions.some((p) => p.$ && p.$['android:name'] === perm)) {
      permissions.push({ $: { 'android:name': perm } });
    }
  }
  manifest.manifest['uses-permission'] = permissions;
  return config;
}

// ---------------------------------------------------------------------------
// Phone app build.gradle: wearable dependency for the relay + wearApp embed.
// ---------------------------------------------------------------------------

function addPhoneWearDeps(config) {
  let contents = config.modResults.contents;
  if (!contents.includes('play-services-wearable')) {
    contents = contents.replace(
      'dependencies {',
      `dependencies {
    // TYB watch companion (Wear OS). play-services-wearable powers the
    // Data Layer bridge; coroutines-play-services adds Task.await().
    implementation("com.google.android.gms:play-services-wearable:18.1.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.10.2")
    // NOT using wearApp project(':wear') here: that legacy micro-APK
    // embedding requires the wear module's applicationId to exactly match
    // the phone app's (Gradle's handleReleaseMicroApk fails otherwise), and
    // only exists for pre-Wear-2.0 watches anyway. This module targets
    // minSdk 30 (Wear OS 3+), which is distributed standalone — its own APK,
    // built and shipped separately (./gradlew :wear:bundleRelease), not
    // bundled inside the phone release.`
    );
  }
  // TybWearableListenerService (added by addWearableListener above) also
  // registers the deprecated BIND_LISTENER action, which fails the phone
  // app's own lintVitalRelease the same way it did the wear module's — see
  // that function's build.gradle for the full rationale.
  if (!contents.includes('WearableBindListener')) {
    contents = contents.replace(
      'android {',
      `android {
    lint {
        disable 'WearableBindListener'
    }`
    );
  }
  config.modResults.contents = contents;
  return config;
}

function includeWearModule(config) {
  const contents = config.modResults.contents;
  if (!contents.includes("include ':wear'")) {
    config.modResults.contents = `${contents}\ninclude ':wear'\n`;
  }
  return config;
}

// The phone relay Kotlin is an inline module, so it is compiled inside the
// `:expo` gradle subproject (whose sources get the mirrored files). Put the
// Wearable Data Layer + coroutines deps on that subproject's classpath via the
// root build.gradle so the relay resolves them.
function addWearableDepsToExpoModule(config) {
  const contents = config.modResults.contents;
  if (contents.includes('TYB watch relay deps')) return config;
  config.modResults.contents = `${contents}

// TYB watch relay deps: the Kotlin inline module (modules/phone) compiles
// inside the :expo subproject and needs the Wearable Data Layer API.
subprojects { subproject ->
  if (subproject.name == "expo") {
    subproject.afterEvaluate {
      subproject.dependencies.add("api", "com.google.android.gms:play-services-wearable:18.1.0")
      subproject.dependencies.add("api", "org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.10.2")
    }
  }
}
`;
  return config;
}

// ---------------------------------------------------------------------------
// Wear OS module: copied from native/wear into android/wear on every prebuild.
// ---------------------------------------------------------------------------

function copyWearModule(config) {
  const projectRoot = config.modRequest.projectRoot;
  const targetDir = path.join(projectRoot, 'android', 'wear');
  fs.rmSync(targetDir, { recursive: true, force: true });
  copyDir(WEAR_SOURCE_DIR, targetDir);
  return config;
}

function copyDir(src, dest) {
  if (!fs.existsSync(src)) return;
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const s = path.join(src, entry.name);
    const d = path.join(dest, entry.name);
    if (entry.isDirectory()) {
      copyDir(s, d);
    } else {
      fs.copyFileSync(s, d);
    }
  }
}

// ---------------------------------------------------------------------------
// watchOS target: TYB Watch embedded in the main app via xcode.
// ---------------------------------------------------------------------------

function addWatchOSTarget(config) {
  applyWatchTarget(config.modResults, {
    version: config.version,
    buildNumber: config.ios && config.ios.buildNumber,
  });
  return config;
}

/** Apply the TYB Watch target to an xcode pbxProject instance. The watch
 *  app's version must match the phone app's (App Store Connect rejects an
 *  embedded watch app whose CFBundleShortVersionString differs), so it is
 *  taken from app.json rather than hard-coded. */
function applyWatchTarget(project, { version, buildNumber } = {}) {
  let watchUuid = uuidForTarget(project, WATCH_APP_NAME);
  if (!watchUuid) {
    // watch2_app also creates the "Embed Watch Content" phase and the companion
    // dependency, but that product type triggers the legacy CopyAndPreserveArchs
    // task that collides with CreateUniversalBinary on multi-arch simulator
    // builds. Keep it for the embed mechanics, then switch to the modern
    // single-target watch app product type.
    const added = project.addTarget(WATCH_APP_NAME, 'watch2_app', WATCH_APP_NAME, WATCH_BUNDLE_ID);
    watchUuid = added.uuid;
    project.pbxNativeTargetSection()[watchUuid].productType = '"com.apple.product-type.application"';
  }

  // addTarget leaves the target with no build phases; add the ones the watch
  // app needs so its sources land on the watch target (not the phone app) and
  // its asset catalog gets compiled.
  if (!targetHasPhase(project, watchUuid, 'PBXSourcesBuildPhase', 'Sources')) {
    project.addBuildPhase([], 'PBXSourcesBuildPhase', 'Sources', watchUuid);
  }
  if (!targetHasPhase(project, watchUuid, 'PBXResourcesBuildPhase', 'Resources')) {
    project.addBuildPhase([], 'PBXResourcesBuildPhase', 'Resources', watchUuid);
  }

  const settings = {
    SDKROOT: 'watchos',
    TARGETED_DEVICE_FAMILY: '4',
    WATCHOS_DEPLOYMENT_TARGET: '10.0',
    SWIFT_VERSION: '5.0',
    INFOPLIST_FILE: `"../native/watch/Info.plist"`,
    CODE_SIGN_ENTITLEMENTS: `"../native/watch/TybWatch.entitlements"`,
    PRODUCT_BUNDLE_IDENTIFIER: `"${WATCH_BUNDLE_ID}"`,
    PRODUCT_NAME: '"TYB Watch"',
    MARKETING_VERSION: `"${version || '1.0.0'}"`,
    CURRENT_PROJECT_VERSION: `"${buildNumber || '1'}"`,
    LD_RUNPATH_SEARCH_PATHS: '"$(inherited) @executable_path/Frameworks"',
    ONLY_ACTIVE_ARCH: 'NO',
    SKIP_INSTALL: 'YES',
    APPLICATION_EXTENSION_API_ONLY: 'NO',
    ASSETCATALOG_COMPILER_APPICON_NAME: 'AppIcon',
  };
  setTargetBuildSettings(project, watchUuid, settings);

  const mainGroup = project.getFirstProject().firstProject.mainGroup;
  for (const file of fs.readdirSync(WATCH_SOURCE_DIR).sort()) {
    if (!file.endsWith('.swift')) continue;
    project.addSourceFile(
      path.join('..', 'native', 'watch', file),
      { target: watchUuid },
      mainGroup
    );
  }

  ensureWatchAssets(project, watchUuid);

  ensureWatchDependency(project, watchUuid);
}

// The watch target needs its own AppIcon (single-size watchOS 1024x1024). The
// xcode lib's addResourceFile stamps a generic file type, so write the asset
// catalog reference by hand (folder.assetcatalog) and attach it to the watch
// Resources phase.
function ensureWatchAssets(project, watchUuid) {
  const objs = project.hash.project.objects;
  const mainGroup = project.getFirstProject().firstProject.mainGroup;

  const name = 'Assets.xcassets';
  const relPath = path.join('..', 'native', 'watch', 'Assets.xcassets');

  let fileRefUuid = null;
  const refs = objs.PBXFileReference || {};
  for (const key of Object.keys(refs)) {
    const ref = refs[key];
    if (ref && typeof ref.path === 'string' && ref.path.replace(/^"|"$/g, '') === relPath) {
      fileRefUuid = key;
      break;
    }
  }

  if (!fileRefUuid) {
    fileRefUuid = project.generateUuid();
    objs.PBXFileReference[fileRefUuid] = {
      isa: 'PBXFileReference',
      lastKnownFileType: 'folder.assetcatalog',
      name,
      path: `"${relPath}"`,
      sourceTree: '"<group>"',
    };
    objs.PBXFileReference[`${fileRefUuid}_comment`] = name;

    if (!objs.PBXGroup[mainGroup].children) objs.PBXGroup[mainGroup].children = [];
    objs.PBXGroup[mainGroup].children.push({ value: fileRefUuid, comment: name });
  }

  // Reuse an existing build file for this ref, or create one.
  let buildFileUuid = null;
  for (const key of Object.keys(objs.PBXBuildFile || {})) {
    const bf = objs.PBXBuildFile[key];
    if (bf && bf.fileRef === fileRefUuid) {
      buildFileUuid = key;
      break;
    }
  }
  if (!buildFileUuid) {
    buildFileUuid = project.generateUuid();
    objs.PBXBuildFile[buildFileUuid] = {
      isa: 'PBXBuildFile',
      fileRef: fileRefUuid,
      fileRef_comment: name,
    };
    objs.PBXBuildFile[`${buildFileUuid}_comment`] = `${name} in Resources`;
  }

  // Ensure the build file sits in the watch target's Resources phase.
  const target = project.pbxNativeTargetSection()[watchUuid];
  const phases = (target.buildPhases || []).map((p) => p.value);
  for (const phaseUuid of phases) {
    const phase = objs.PBXResourcesBuildPhase[phaseUuid];
    if (!phase) continue;
    phase.files = phase.files || [];
    const already = phase.files.some((f) => f.value === buildFileUuid);
    if (!already) {
      phase.files.push({ value: buildFileUuid, comment: `${name} in Resources` });
    }
    break;
  }
}

// The xcode lib's addTargetDependency silently no-ops when the project has no
// PBXTargetDependency/PBXContainerItemProxy sections yet (true for this app),
// leaving the main target with an empty `dependencies` list and the watch app
// never building as part of the TYB scheme. Write the dependency explicitly.
function ensureWatchDependency(project, watchUuid) {
  const mainUuid = project.getFirstTarget().uuid;
  const objs = project.hash.project.objects;
  if (!objs.PBXContainerItemProxy) objs.PBXContainerItemProxy = {};
  if (!objs.PBXTargetDependency) objs.PBXTargetDependency = {};

  const nativeTargets = project.pbxNativeTargetSection();
  const mainTarget = nativeTargets[mainUuid];
  if (!mainTarget) return;

  const already = (mainTarget.dependencies || []).some((d) => {
    const dep = objs.PBXTargetDependency[d.value];
    return dep && dep.target === watchUuid;
  });
  if (already) return;

  const itemProxyUuid = project.generateUuid();
  const targetDepUuid = project.generateUuid();
  objs.PBXContainerItemProxy[itemProxyUuid] = {
    isa: 'PBXContainerItemProxy',
    containerPortal: project.hash.project.rootObject,
    containerPortal_comment: project.hash.project.rootObject_comment,
    proxyType: 1,
    remoteGlobalIDString: watchUuid,
    remoteInfo: `"${WATCH_APP_NAME}"`,
  };
  objs.PBXContainerItemProxy[`${itemProxyUuid}_comment`] = 'PBXContainerItemProxy';
  objs.PBXTargetDependency[targetDepUuid] = {
    isa: 'PBXTargetDependency',
    target: watchUuid,
    target_comment: nativeTargets[watchUuid].name,
    targetProxy: itemProxyUuid,
    targetProxy_comment: 'PBXContainerItemProxy',
  };
  objs.PBXTargetDependency[`${targetDepUuid}_comment`] = 'PBXTargetDependency';
  mainTarget.dependencies = mainTarget.dependencies || [];
  mainTarget.dependencies.push({ value: targetDepUuid, comment: 'PBXTargetDependency' });
}

/** PBXNativeTarget objects don't carry their own uuid; find it via the section keys. */
function uuidForTarget(project, name) {
  const section = project.pbxNativeTargetSection();
  for (const key of Object.keys(section)) {
    const target = section[key];
    if (target && target.name && target.name.replace(/"/g, '') === name) {
      return key;
    }
  }
  return null;
}

function targetHasPhase(project, targetUuid, phaseType, phaseComment) {
  const target = project.pbxNativeTargetSection()[targetUuid];
  if (!target || !target.buildPhases) return false;
  return target.buildPhases.some((p) => p.comment === phaseComment);
}

function setTargetBuildSettings(project, targetUuid, settings) {
  const target = project.pbxNativeTargetSection()[targetUuid];
  const listId = target && target.buildConfigurationList;
  const list = listId && project.pbxXCConfigurationList()[listId];
  if (!list) return;
  const cfgs = project.pbxXCBuildConfigurationSection();
  for (const bref of list.buildConfigurations) {
    const cfg = cfgs[bref.value];
    if (!cfg) continue;
    for (const [key, value] of Object.entries(settings)) {
      cfg.buildSettings[key] = value;
    }
  }
}

module.exports = withTybWatch;
module.exports.applyWatchTarget = applyWatchTarget;
module.exports.WATCH_APP_NAME = WATCH_APP_NAME;
module.exports.PHONE_MODULE_DIR = PHONE_MODULE_DIR;
