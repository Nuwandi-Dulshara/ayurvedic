import { useState } from 'react';
import availableImages from 'virtual:available-images';
import imageManifest from '../../../image-manifest.json';
const assets = Object.fromEntries(imageManifest.map(entry => [entry.filename, entry]));
export function Photo({ name, alt, eager = false, className = '' }) {
  const asset = assets[name];
  const [failed, setFailed] = useState(false);
  return <figure className={'photo ' + className} style={{ aspectRatio: asset.width + ' / ' + asset.height }}>
    {failed || !availableImages.includes(name) ? <span>{alt}</span> : <img src={import.meta.env.BASE_URL + asset.path.replace('frontend/public/', '')} alt={alt} width={asset.width} height={asset.height} loading={eager ? 'eager' : 'lazy'} onError={() => setFailed(true)} />}
  </figure>;
}
