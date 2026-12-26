// Günlük çalışma bildirimi: uygulama kapalıyken gelen bildirimi gösterir, dokununca ilgili sayfayı açar.
self.addEventListener('push', (event) => {
  const { title, body, url } = event.data.json();
  event.waitUntil(self.registration.showNotification(title, { body, icon: '/icon.png', tag: 'gunluk', data: { url } }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL(event.notification.data.url, self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: 'window' }).then((open) => (open.length ? open[0].focus().then((w) => w.navigate(url)) : self.clients.openWindow(url))),
  );
});
