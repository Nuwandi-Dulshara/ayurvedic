import { post, resource, subscribe } from './api';
export const notificationService = { ...resource('/notifications'), readAll: () => post('/notifications/read-all'), subscribeToList: onUpdate => subscribe('/notifications/ws', onUpdate) };
