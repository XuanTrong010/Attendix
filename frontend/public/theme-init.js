/* Attendix Dual Theme early anti-flash bootstrap (external script compliant with strict CSP script-src 'self') */
(function () {
  var STORAGE_KEY = 'attendix_theme_preference'
  var pref = 'light'
  try {
    var saved = window.localStorage.getItem(STORAGE_KEY)
    if (saved === 'light' || saved === 'dark' || saved === 'system') {
      pref = saved
    }
  } catch (_) {
    // Ignore storage access restrictions (e.g. private mode)
  }

  var isDark = false
  if (pref === 'dark') {
    isDark = true
  } else if (pref === 'system') {
    try {
      isDark = Boolean(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches)
    } catch (_) {
      isDark = false
    }
  }

  var resolved = isDark ? 'obsidian' : 'academic-navy'
  var root = document.documentElement
  root.dataset.theme = resolved
  root.dataset.themePreference = pref
  root.style.colorScheme = isDark ? 'dark' : 'light'
  root.style.backgroundColor = isDark ? '#101114' : '#F1F5F9'

  var metaTheme = document.querySelector('meta[name="theme-color"]')
  if (metaTheme) {
    metaTheme.setAttribute('content', isDark ? '#101114' : '#142C49')
  }
})()
