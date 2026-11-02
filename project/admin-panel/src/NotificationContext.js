import React, { createContext, useContext, useState, useCallback, useEffect, useRef } from 'react';
import { getNotifications, markNotificationsRead, deleteNotification as apiDeleteNotif, clearNotifications } from './api';
import { useBot } from './BotContext';

const NotificationContext = createContext();

const POLL_INTERVAL = 30000; // 30 seconds

export function NotificationProvider({ children }) {
  const { selectedBotId } = useBot();
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const pollRef = useRef(null);

  const fetchNotifications = useCallback(async (silent = false) => {
    if (!selectedBotId) return;
    try {
      if (!silent) setLoading(true);
      const res = await getNotifications({ bot_id: selectedBotId });
      const data = res.data;
      setNotifications(
        data.items.map((n) => ({
          id: n.id,
          type: n.type,
          title: n.title,
          desc: n.description,
          read: n.read,
          reference_id: n.reference_id,
          // The backend sends UTC without the Z suffix
          time: new Date(n.created_at && !String(n.created_at).endsWith('Z') ? n.created_at + 'Z' : n.created_at).getTime(),
        }))
      );
      setUnreadCount(data.unread_count);
    } catch {
      // Notifications are not critical, so failures stay silent
    } finally {
      if (!silent) setLoading(false);
    }
  }, [selectedBotId]);

  useEffect(() => {
    fetchNotifications();
  }, [fetchNotifications]);

  useEffect(() => {
    pollRef.current = setInterval(() => fetchNotifications(true), POLL_INTERVAL);
    return () => clearInterval(pollRef.current);
  }, [fetchNotifications]);

  const markAsRead = useCallback(async (id) => {
    // Update the UI right away, before the server confirms
    setNotifications((prev) => prev.map((n) => n.id === id ? { ...n, read: true } : n));
    setUnreadCount((prev) => Math.max(0, prev - 1));
    try {
      await markNotificationsRead({ id }, selectedBotId);
    } catch {
      fetchNotifications(true); // on error, reload the real state from the server
    }
  }, [selectedBotId, fetchNotifications]);

  const markAllRead = useCallback(async () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
    setUnreadCount(0);
    try {
      await markNotificationsRead({ all: true }, selectedBotId);
    } catch {
      fetchNotifications(true);
    }
  }, [selectedBotId, fetchNotifications]);

  const deleteNotif = useCallback(async (id) => {
    const was = notifications.find((n) => n.id === id);
    setNotifications((prev) => prev.filter((n) => n.id !== id));
    if (was && !was.read) setUnreadCount((prev) => Math.max(0, prev - 1));
    try {
      await apiDeleteNotif(id);
    } catch {
      fetchNotifications(true);
    }
  }, [notifications, fetchNotifications]);

  const clearAll = useCallback(async () => {
    setNotifications([]);
    setUnreadCount(0);
    try {
      await clearNotifications(selectedBotId);
    } catch {
      fetchNotifications(true);
    }
  }, [selectedBotId, fetchNotifications]);

  return (
    <NotificationContext.Provider value={{ notifications, unreadCount, loading, markAsRead, markAllRead, deleteNotif, clearAll, refresh: fetchNotifications }}>
      {children}
    </NotificationContext.Provider>
  );
}

export function useNotifications() {
  return useContext(NotificationContext);
}
