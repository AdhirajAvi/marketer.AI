import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { LogOut, Menu, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";

const navLinkClass = ({ isActive }) =>
  `px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
    isActive
      ? "bg-slate-900 text-white"
      : "text-slate-600 hover:text-slate-900 hover:bg-slate-100"
  }`;

export default function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const handleLogout = () => {
    logout();
    setMenuOpen(false);
    navigate("/");
  };

  const closeMenu = () => setMenuOpen(false);

  return (
    <header className="bg-white border-b border-slate-200">
      <div className="max-w-5xl mx-auto px-4 h-14 flex items-center justify-between">
        <Link
          to="/"
          onClick={closeMenu}
          className="text-base font-semibold text-slate-900 tracking-tight"
        >
          BrandForge AI
        </Link>

        {/* Desktop navigation */}
        <nav className="hidden md:flex items-center gap-2">
          {user ? (
            <>
              <NavLink to="/dashboard" className={navLinkClass}>
                Dashboard
              </NavLink>
              <NavLink to="/brands/new" className={navLinkClass}>
                New Brand
              </NavLink>
              <NavLink to="/campaigns/new" className={navLinkClass}>
                New Campaign
              </NavLink>
              <span className="text-sm text-slate-500 px-2 border-l border-slate-200 ml-1">
                {user.name}
              </span>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 cursor-pointer"
              >
                <LogOut className="w-4 h-4" />
                Logout
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login" className={navLinkClass}>
                Login
              </NavLink>
              <NavLink to="/register" className={navLinkClass}>
                Register
              </NavLink>
            </>
          )}
        </nav>

        {/* Mobile hamburger toggle */}
        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          aria-label="Toggle navigation menu"
          className="md:hidden p-2 rounded-md text-slate-600 hover:text-slate-900 hover:bg-slate-100 cursor-pointer"
        >
          {menuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {/* Mobile menu */}
      {menuOpen && (
        <nav className="md:hidden border-t border-slate-200 px-4 py-3 flex flex-col gap-2 bg-white">
          {user ? (
            <>
              <NavLink to="/dashboard" onClick={closeMenu} className={navLinkClass}>
                Dashboard
              </NavLink>
              <NavLink to="/brands/new" onClick={closeMenu} className={navLinkClass}>
                New Brand
              </NavLink>
              <NavLink to="/campaigns/new" onClick={closeMenu} className={navLinkClass}>
                New Campaign
              </NavLink>
              <div className="pt-2 mt-1 border-t border-slate-100 flex items-center justify-between">
                <span className="text-sm text-slate-500">{user.name}</span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium text-slate-700 hover:bg-slate-100 cursor-pointer"
                >
                  <LogOut className="w-4 h-4" />
                  Logout
                </button>
              </div>
            </>
          ) : (
            <>
              <NavLink to="/login" onClick={closeMenu} className={navLinkClass}>
                Login
              </NavLink>
              <NavLink to="/register" onClick={closeMenu} className={navLinkClass}>
                Register
              </NavLink>
            </>
          )}
        </nav>
      )}
    </header>
  );
}
