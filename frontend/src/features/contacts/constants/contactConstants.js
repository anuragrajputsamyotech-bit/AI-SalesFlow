export function formatDateTime(value) {
  if (!value) {
    return '—';
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return '—';
  }
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}

export function formatShortId(uuid) {
  if (!uuid) {
    return '';
  }
  return `${String(uuid).slice(0, 8)}...`;
}

export function getContactInitials(fullName) {
  if (!fullName) {
    return 'C';
  }
  return fullName
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join('');
}
