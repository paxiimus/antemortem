// app.json is the app's config. This file only changes it for `make apk-local` (APP_VARIANT=local):
// a separate package id and name, so it installs beside the store app; no app links, so links in emails
// still open the real app; and plain HTTP allowed, because the local Docker backend has no TLS.
const { withAndroidManifest } = require("expo/config-plugins");

module.exports = ({ config }) => {
  if (process.env.APP_VARIANT !== "local") return config;
  const local = {
    ...config,
    name: `${config.name} Local`,
    android: { ...config.android, package: `${config.android.package}.local`, intentFilters: [] },
  };
  return withAndroidManifest(local, c => {
    c.modResults.manifest.application[0].$["android:usesCleartextTraffic"] = "true";
    return c;
  });
};
