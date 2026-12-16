import logo from '../assets/compass-logo.png'

/** COMPASS's logo, beside the title of its pages (Home, Joiners, a joiner, Buddies, Clubs, Reports). */
export default function CompassLogo() {
  return <img src={logo} alt="COMPASS buddy program" className="h-10 w-auto shrink-0 sm:h-14" />
}
