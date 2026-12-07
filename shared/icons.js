const paths = {
  dashboard: '<rect x="3.5" y="3.5" width="7" height="7" rx="1.4"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.4"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.4"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.4"/>',
  patients: '<path d="M16 20v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 4 18.5V20M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM16 4.2a3.5 3.5 0 0 1 0 6.6M17 15h1.5a3.5 3.5 0 0 1 3.5 3.5V20"/>',
  professionals: '<path d="M8 4.5h8v5a4 4 0 0 1-8 0v-5ZM8 7H5.5v2.5A3.5 3.5 0 0 0 9 13M16 7h2.5v2.5A3.5 3.5 0 0 1 15 13M12 13.5V18M8 21h8M9 18h6"/>',
  medications: '<path d="m9.3 14.7 5.4-5.4a3.8 3.8 0 0 1 5.4 5.4l-5.4 5.4a3.8 3.8 0 0 1-5.4-5.4Z"/><path d="m11.8 12.2 5.4 5.4"/>',
  treatments: '<path d="M7 3.8h8l4 4V20a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 20V5.3a1.5 1.5 0 0 1 1.5-1.5ZM14.5 4v4h4M8 13h8M8 17h5"/>',
  interactions: '<path d="M12 3 3.8 7.5v9L12 21l8.2-4.5v-9L12 3Z"/><path d="m8.7 12 2.1 2.1 4.7-4.8"/>',
  history: '<path d="M3 12a9 9 0 1 0 2.6-6.4L3 8M3 4v4h4M12 7v5l3 2"/>',
  alerts: '<path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9ZM10 21h4"/>',
  links: '<path d="M10 13.5 8.5 15a4 4 0 0 1-5.7-5.7l3-3a4 4 0 0 1 5.7 0M14 10.5l1.5-1.5a4 4 0 0 1 5.7 5.7l-3 3a4 4 0 0 1-5.7 0M8.5 15.5l7-7"/>',
  forms: '<path d="M8 4H6.5A2.5 2.5 0 0 0 4 6.5v13A2.5 2.5 0 0 0 6.5 22h11a2.5 2.5 0 0 0 2.5-2.5v-13A2.5 2.5 0 0 0 17.5 4H16M9 3h6v4H9zM8 12h8M8 16h8"/>',
  audit: '<path d="M4 5h16M4 10h16M4 15h10M4 20h8M18 15l3 3-3 3M21 18h-6"/>',
  requests: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v13a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 18.5v-13Z"/><path d="M7.5 8h9M7.5 12h6M7.5 16h3"/>',
  chevron: '<path d="m14.5 5-7 7 7 7"/>'
};

export function icon(name) {
  const contents = paths[name] || paths.dashboard;
  return '<svg class="ui-icon ui-icon-' + name + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + contents + '</svg>';
}
