import { download, id, post, resource, subscribe } from './api';

const path = key => '/conversations/' + id(key);
export const messageService = {
  ...resource('/conversations'),
  send: (key, data) => post(path(key) + '/messages', data),
  read: key => post(path(key) + '/read'),
  download: (key, attachment) => download(path(key) + '/attachments/' + id(attachment)),
  subscribe: (key, onUpdate) => subscribe(path(key) + '/ws', onUpdate),
};
