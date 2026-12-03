import { get, resource } from './api';
export const modelService = { ...resource('/admin/models'), performance: signal => get('/admin/model-performance', undefined, signal) };
