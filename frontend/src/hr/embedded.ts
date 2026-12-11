/** Shown inside another site's page (the LMS, in an iframe)? Then the LMS's own menu takes the place of
 * COMPASS's, and people are added from the LMS's Learners page, not here. Opened directly, COMPASS looks
 * and works as always. */
function inFrame() {
  try {
    return window.self !== window.top
  } catch {
    return true // a browser that will not say is showing us inside another site
  }
}

export const EMBEDDED = inFrame()
