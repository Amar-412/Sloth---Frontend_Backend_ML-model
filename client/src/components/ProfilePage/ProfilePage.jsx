import { useEffect, useRef, useState } from 'react';
import { useApp } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import UserAvatar from '../UserAvatar/UserAvatar';
import { getUserProfile, updateUserProfile } from '../../services/apiClient';
import './ProfilePage.css';

const GENDERS = [
  { value: 'male', label: 'Male' },
  { value: 'female', label: 'Female' },
  { value: 'non-binary', label: 'Non-binary' },
  { value: 'prefer-not-to-say', label: 'Prefer not to say' },
];

const PROFESSIONS = [
  'Data Analyst',
  'Software Engineer',
  'Researcher',
  'Student',
  'Manager',
  'Other',
];

export default function ProfilePage() {
  const {
    profile,
    profileEditing,
    setProfileEditing,
    uploadProfileImage,
    updateProfile,
    setView,
  } = useApp();
  const { user, updateUser } = useAuth();
  const [form, setForm] = useState({ ...profile });
  const [isSaving, setIsSaving] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (!user?.id) return;
    let isActive = true;

    setIsLoading(true);
    getUserProfile(user.id)
      .then((data) => {
        if (!isActive) return;
        const updates = {
          name: data.name,
          email: data.email,
          gender: data.gender ?? 'prefer-not-to-say',
          profession: data.profession ?? '',
        };

        updateProfile(updates);
        updateUser(updates);
        setForm((prev) => ({ ...prev, ...updates }));
      })
      .catch((error) => {
        console.error('Failed to load profile', error);
      })
      .finally(() => {
        if (isActive) setIsLoading(false);
      });

    return () => {
      isActive = false;
    };
  }, [user?.id, updateProfile, updateUser]);

  const handleChange = (field, value) => {
    setForm((f) => ({ ...f, [field]: value }));
  };

  const handleEdit = () => {
    setForm({ ...profile });
    setProfileEditing(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!user?.id) return;

    setIsSaving(true);
    try {
      const payload = {
        name: form.name?.trim(),
        gender: form.gender || null,
        profession: form.profession?.trim() || null,
      };
      const response = await updateUserProfile(user.id, payload);
      const updates = {
        name: response.name ?? payload.name,
        email: response.email ?? form.email,
        gender: response.gender ?? payload.gender ?? 'prefer-not-to-say',
        profession: response.profession ?? payload.profession ?? '',
      };

      updateProfile(updates);
      updateUser(updates);
      setForm((prev) => ({ ...prev, ...updates }));
      setProfileEditing(false);
    } catch (error) {
      console.error('Profile update failed', error);
    } finally {
      setIsSaving(false);
    }
  };

  const handleCancel = () => {
    setForm({ ...profile });
    setProfileEditing(false);
  };

  const handleImageSelect = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    uploadProfileImage(file);
    const reader = new FileReader();
    reader.onload = () => {
      setForm((f) => ({ ...f, avatarUrl: reader.result, avatar: '' }));
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const handleRemoveImage = () => {
    updateProfile({ avatarUrl: null, avatar: '🦥' });
    setForm((f) => ({ ...f, avatarUrl: null, avatar: '🦥' }));
  };

  const displayAvatar = profileEditing ? { ...profile, ...form } : profile;

  return (
    <div className="profile-page">
      <div className="profile-page-header">
        <button type="button" className="back-btn" onClick={() => setView('chat')}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          Back to chat
        </button>
        <h1>Profile</h1>
      </div>

      <form className="profile-card glass-card" onSubmit={handleSave}>
        <div className="profile-avatar-section">
          <div className="profile-picture">
            {displayAvatar.avatarUrl ? (
              <img src={displayAvatar.avatarUrl} alt="" className="profile-picture-img" />
            ) : (
              <span className="avatar-display">{displayAvatar.avatar || '🦥'}</span>
            )}
          </div>
          {profileEditing && (
            <div className="avatar-upload-actions">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                className="avatar-file-input"
                onChange={handleImageSelect}
                aria-label="Upload profile picture"
              />
              <button
                type="button"
                className="btn btn--secondary btn--small"
                onClick={() => fileInputRef.current?.click()}
              >
                Upload photo
              </button>
              {(profile.avatarUrl || form.avatarUrl) && (
                <button type="button" className="btn btn--ghost btn--small" onClick={handleRemoveImage}>
                  Remove
                </button>
              )}
            </div>
          )}
        </div>

        <div className="profile-fields">
          <label className="field-group">
            <span className="field-label">Name</span>
            {profileEditing ? (
              <input
                type="text"
                value={form.name}
                onChange={(e) => handleChange('name', e.target.value)}
                placeholder="Your name"
              />
            ) : (
              <span className="field-value">{profile.name}</span>
            )}
          </label>

          <label className="field-group">
            <span className="field-label">Email</span>
            {profileEditing ? (
              <input
                type="email"
                value={form.email}
                readOnly
                aria-readonly="true"
              />
            ) : (
              <span className="field-value">{profile.email}</span>
            )}
          </label>

          <label className="field-group">
            <span className="field-label">Password</span>
            <span className="field-value">••••••••</span>
          </label>

          <label className="field-group">
            <span className="field-label">Gender</span>
            {profileEditing ? (
              <select
                value={form.gender}
                onChange={(e) => handleChange('gender', e.target.value)}
              >
                {GENDERS.map((g) => (
                  <option key={g.value} value={g.value}>{g.label}</option>
                ))}
              </select>
            ) : (
              <span className="field-value">
                {GENDERS.find((g) => g.value === profile.gender)?.label ?? profile.gender}
              </span>
            )}
          </label>

          <label className="field-group">
            <span className="field-label">Profession</span>
            {profileEditing ? (
              <input
                type="text"
                list="professions"
                value={form.profession}
                onChange={(e) => handleChange('profession', e.target.value)}
              />
            ) : (
              <span className="field-value">{profile.profession}</span>
            )}
            <datalist id="professions">
              {PROFESSIONS.map((p) => (
                <option key={p} value={p} />
              ))}
            </datalist>
          </label>
        </div>

        <div className="profile-actions">
          {profileEditing ? (
            <>
              <button type="button" className="btn btn--secondary" onClick={handleCancel}>
                Cancel
              </button>
              <button type="submit" className="btn btn--primary" disabled={isSaving || isLoading}>
                {isSaving ? 'Saving…' : 'Save Changes'}
              </button>
            </>
          ) : (
            <button type="button" className="btn btn--primary" onClick={handleEdit}>
              Edit Profile
            </button>
          )}
        </div>
      </form>

      {!profileEditing && (
        <div className="profile-preview-card glass-card">
          <p className="preview-label">Preview</p>
          <div className="profile-preview-row">
            <UserAvatar size="lg" />
            <span className="preview-name">{profile.name}</span>
          </div>
        </div>
      )}
    </div>
  );
}
