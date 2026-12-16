import logo from '../assets/groundup-logo.png'

/** GroundUp's logo, beside the title of its pages (Induction setup, a joiner's plan, Induction reports). */
export default function GroundUpLogo() {
  return <img src={logo} alt="GroundUp" className="h-10 w-auto shrink-0 rounded-lg shadow-sm sm:h-14" />
}
