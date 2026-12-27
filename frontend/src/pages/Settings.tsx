import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2, LogOut, Menu, Save, User } from 'lucide-react';
import { toast } from 'sonner';
import { updateProfile } from '../api/auth';
import { extractApiError } from '../api/axios';
import { AppLayout } from '../components/layout/AppLayout';
import { useAuth } from '../contexts/AuthContext';
import type { DietType } from '../types/auth';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const ALLERGEN_OPTIONS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];

export default function Settings() {
  const { user, logout, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const [name, setName] = useState(user?.name || '');
  const [city, setCity] = useState(user?.city || 'Bengaluru');
  const [address, setAddress] = useState(user?.address || '');
  const [diet, setDiet] = useState<DietType>((user?.diet as DietType) || 'veg');
  const [allergens, setAllergens] = useState<string[]>(user?.allergens || []);
  const [defaultBudget, setDefaultBudget] = useState(
    user?.default_budget ? String(user.default_budget) : ''
  );
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!user) return;
    setName(user.name || '');
    setCity(user.city || 'Bengaluru');
    setAddress(user.address || '');
    setDiet((user.diet as DietType) || 'veg');
    setAllergens(user.allergens || []);
    setDefaultBudget(user.default_budget ? String(user.default_budget) : '');
  }, [user]);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const budgetNum = defaultBudget.trim() ? Number(defaultBudget) : undefined;
      await updateProfile({
        name: name.trim() || undefined,
        city,
        address: address.trim() || undefined,
        diet,
        allergens,
        default_budget: budgetNum && budgetNum > 0 ? budgetNum : undefined,
      });
      await refreshUser();
      toast.success('Profile updated successfully.');
    } catch (err) {
      toast.error(extractApiError(err, 'Could not update profile.'));
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <AppLayout sidebarOpen={sidebarOpen} onCloseSidebar={() => setSidebarOpen(false)}>
      <header className="flex items-center gap-3 border-b border-border-subtle bg-white px-4 py-3.5 sm:px-6">
        <button
          type="button"
          onClick={() => setSidebarOpen(true)}
          aria-label="Open menu"
          className="rounded-lg p-1.5 text-ink-muted hover:bg-[#F5F1EC] lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div>
          <h1 className="text-base font-bold text-ink">Settings & Profile</h1>
          <p className="text-xs text-ink-muted">Update your city, delivery address, and dietary rules</p>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto p-4 sm:p-6">
        <div className="mx-auto max-w-2xl space-y-5">
          <form
            onSubmit={handleSave}
            className="rounded-2xl border border-border-subtle bg-white p-6"
          >
            <div className="mb-5 flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
                <User className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-ink">{user?.name || 'Twiggy Genie User'}</h2>
                <p className="text-xs text-ink-muted">{user?.email}</p>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="s-name" className="mb-1.5 block text-sm font-medium text-ink">
                  Name
                </label>
                <input
                  id="s-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your name"
                  className="w-full rounded-xl border border-border-subtle px-3.5 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <div>
                <label htmlFor="s-city" className="mb-1.5 block text-sm font-medium text-ink">
                  City
                </label>
                <select
                  id="s-city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="w-full rounded-xl border border-border-subtle bg-white px-3.5 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="s-diet" className="mb-1.5 block text-sm font-medium text-ink">
                  Dietary Preference
                </label>
                <select
                  id="s-diet"
                  value={diet}
                  onChange={(e) => setDiet(e.target.value as DietType)}
                  className="w-full rounded-xl border border-border-subtle bg-white px-3.5 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                >
                  <option value="veg">Vegetarian</option>
                  <option value="jain">Jain</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="nonveg">Non-Vegetarian</option>
                </select>
              </div>

              <div>
                <label htmlFor="s-budget" className="mb-1.5 block text-sm font-medium text-ink">
                  Default Budget (₹)
                </label>
                <input
                  id="s-budget"
                  type="number"
                  min={50}
                  value={defaultBudget}
                  onChange={(e) => setDefaultBudget(e.target.value)}
                  placeholder="500"
                  className="w-full rounded-xl border border-border-subtle px-3.5 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <div className="sm:col-span-2">
                <label htmlFor="s-address" className="mb-1.5 block text-sm font-medium text-ink">
                  Delivery Address
                </label>
                <input
                  id="s-address"
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Street, area, landmark"
                  className="w-full rounded-xl border border-border-subtle px-3.5 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <div className="sm:col-span-2">
                <span className="mb-1.5 block text-sm font-medium text-ink">
                  Allergens to avoid
                </span>
                <div className="flex flex-wrap gap-2">
                  {ALLERGEN_OPTIONS.map((a) => {
                    const selected = allergens.includes(a);
                    return (
                      <button
                        key={a}
                        type="button"
                        onClick={() => toggleAllergen(a)}
                        className={
                          selected
                            ? 'rounded-full border border-brand-500 bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700'
                            : 'rounded-full border border-border-subtle bg-white px-3 py-1 text-xs font-medium text-ink-muted hover:border-ink-muted'
                        }
                      >
                        {a.replace('_', ' ')}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-brand-600 disabled:opacity-60"
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
                {saving ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>

          <div className="rounded-2xl border border-border-subtle bg-white p-6">
            <h3 className="text-sm font-semibold text-ink">Session</h3>
            <p className="mt-1 text-xs text-ink-muted">
              Your session uses an HTTP-only cookie. No Commerce API tokens are stored in browser storage.
            </p>
            <button
              type="button"
              onClick={handleLogout}
              className="mt-4 inline-flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-sm font-semibold text-red-700 transition hover:bg-red-100"
            >
              <LogOut className="h-4 w-4" />
              Log Out
            </button>
          </div>
        </div>
      </div>
    </AppLayout>
  );
}
