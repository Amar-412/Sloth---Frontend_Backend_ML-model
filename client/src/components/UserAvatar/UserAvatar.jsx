import { useApp } from '../../context/AppContext';
import './UserAvatar.css';

export default function UserAvatar({ size = 'md', className = '' }) {
  const { profile } = useApp();
  const sizeClass = `user-avatar--${size}`;

  if (profile.avatarUrl) {
    return (
      <img
        src={profile.avatarUrl}
        alt={profile.name || 'Profile'}
        className={`user-avatar user-avatar--img ${sizeClass} ${className}`}
      />
    );
  }

  return (
    <span className={`user-avatar user-avatar--emoji ${sizeClass} ${className}`} aria-hidden="true">
      {profile.avatar || '🦥'}
    </span>
  );
}
