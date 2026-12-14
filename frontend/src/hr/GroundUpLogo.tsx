import logo from '../assets/groundup-logo.png'

/** GroundUp's logo, at the top of its pages (Induction setup, a joiner's plan, Induction reports). */
export default function GroundUpLogo() {
  return <img src={logo} alt="GroundUp" className="mb-4 h-12 w-auto rounded-lg shadow-sm sm:h-14" />
}
