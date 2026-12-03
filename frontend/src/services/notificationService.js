import { post, resource } from './api';
export const notificationService = { ...resource('/notifications'), readAll: () => post('/notifications/read-all') };
