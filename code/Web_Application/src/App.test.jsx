// @vitest-environment jsdom
// AI-USAGE SUMMARY
// Authors: Daniel Winnie
// Tools: Claude Code (Claude Opus), prompted by Daniel Winnie
// Overall AI Contribution: ~90%
// AI-Assisted Areas: whole-app flows clicked through like a person would (FV-95 My Plans onward)
// Human Contributions: Daniel Winnie: requirements and prompts, chose the flows, reviewed every change before committing
// Notes/Verification: npm test; the same flows were also run in a real browser against the running project
// FV-100 (Junshuo Huang): Codex drafted the Message entry regression using a mock chat view.

import React from 'react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from './App.jsx';
import { createBackend, NOW } from './testSupport/fakeBackend.js';

let backend;

beforeAll(() => {
  // jsdom has no native modal dialogs; the real browser checks cover them.
  HTMLDialogElement.prototype.showModal ??= function showModal() { this.open = true; };
  HTMLDialogElement.prototype.close ??= function close() { this.open = false; };
  Element.prototype.scrollIntoView ??= () => {};
});
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(NOW);
  backend = createBackend();
  vi.stubGlobal('fetch', vi.fn(backend.fetch));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

async function logIn(username) {
  const dialog = await screen.findByRole('dialog', { hidden: true });
  // The dialog's contents are only accessible once it has opened.
  await waitFor(() => expect(dialog.open).toBe(true));
  fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: username } });
  fireEvent.change(within(dialog).getByLabelText('Password'), { target: { value: `${username} password` } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Log In' }));
  await screen.findByText(`Signed in as`, { exact: false });
  await waitFor(() => expect(screen.queryByRole('dialog', { hidden: true })).toBeNull());
}
async function logOut() {
  fireEvent.click(screen.getByRole('button', { name: 'Log Out' }));
  await screen.findByRole('dialog', { hidden: true });
}
const goTo = (page) => fireEvent.click(within(screen.getByRole('navigation', { name: 'Main menu' }))
  .getByRole('button', { name: page }));
const eventsPage = () => document.getElementById('events');
const myPlansPage = () => document.querySelector('.my-plans');

describe('My Plans in the whole app', () => {
  it('saves from the event list, shows it in My Plans, and opens its details from there', async () => {
    render(<App />);
    await logIn('alex');
    const card = (await within(eventsPage()).findByRole('heading', { name: 'North End food walk' })).closest('article');
    fireEvent.click(within(card).getByRole('button', { name: 'Save to My Plans: North End food walk' }));
    expect(await within(card).findByText('✓ In My Plans')).toBeTruthy();

    goTo('My Plans');
    const page = myPlansPage();
    expect(await within(page).findByRole('heading', { name: 'North End food walk' })).toBeTruthy();
    expect(within(page).getByRole('region', { name: 'Sunday, November 22, 2026' })).toBeTruthy();

    fireEvent.click(within(page).getByRole('button', { name: 'View details: North End food walk' }));
    // Back on Events, with the details panel open for that event.
    await waitFor(() => expect(eventsPage().closest('[hidden]')).toBeNull());
    const details = (await within(eventsPage()).findByRole('button', { name: 'Close details' })).closest('.panel');
    expect(await within(details).findByText('North End food walk')).toBeTruthy();
    expect(within(details).getByText('✓ In My Plans')).toBeTruthy();
  });

  it('removing in the details view updates the event card and My Plans', async () => {
    backend.plans.set(1, new Map([['sample-1', '2026-11-16T09:00:00Z']]));
    render(<App />);
    await logIn('alex');
    const card = (await within(eventsPage()).findByRole('heading', { name: 'Acoustic evening in Back Bay' })).closest('article');
    expect(await within(card).findByText('✓ In My Plans')).toBeTruthy();
    fireEvent.click(within(card).getByRole('button', { name: 'View details' }));
    const details = (await within(eventsPage()).findByRole('button', { name: 'Close details' })).closest('.panel');
    fireEvent.click(await within(details).findByRole('button', { name: 'Remove from My Plans: Acoustic evening in Back Bay' }));

    expect(await within(card).findByRole('button', { name: 'Save to My Plans: Acoustic evening in Back Bay' })).toBeTruthy();
    goTo('My Plans');
    expect(await within(myPlansPage()).findByRole('heading', { name: 'No plans yet' })).toBeTruthy();
    fireEvent.click(within(myPlansPage()).getByRole('button', { name: 'Browse events' }));
    await waitFor(() => expect(eventsPage().closest('[hidden]')).toBeNull());
  });

  it('keeps plans after signing out and back in, and never shows them to another account', async () => {
    render(<App />);
    await logIn('alex');
    const card = (await within(eventsPage()).findByRole('heading', { name: 'Harbor sunrise run' })).closest('article');
    fireEvent.click(within(card).getByRole('button', { name: /Save to My Plans/ }));
    await within(card).findByText('✓ In My Plans');
    await logOut();

    await logIn('sam');
    const samCard = (await within(eventsPage()).findByRole('heading', { name: 'Harbor sunrise run' })).closest('article');
    await waitFor(() => expect(backend.callsTo('GET', '/api/plans').length).toBeGreaterThanOrEqual(2));
    expect(within(samCard).getByRole('button', { name: /Save to My Plans/ })).toBeTruthy();
    goTo('My Plans');
    expect(await within(myPlansPage()).findByRole('heading', { name: 'No plans yet' })).toBeTruthy();
    await logOut();

    await logIn('alex');
    goTo('My Plans');
    expect(await within(myPlansPage()).findByRole('heading', { name: 'Harbor sunrise run' })).toBeTruthy();
    expect(backend.savedIds(1)).toEqual(['sample-4']);
    expect(backend.savedIds(2)).toEqual([]);
  });

  it('does not ask for plans while nobody is signed in', async () => {
    render(<App />);
    await screen.findByRole('dialog', { hidden: true });
    expect(backend.callsTo('GET', '/api/plans')).toEqual([]);
  });

  it('the details view of an ended, unsaved event says it has ended', async () => {
    backend.plans.set(1, new Map([['past-1', '2026-11-01T09:00:00Z']]));
    render(<App />);
    await logIn('alex');
    goTo('My Plans');
    const past = (await within(myPlansPage()).findByRole('heading', { name: 'Past' })).closest('section');
    fireEvent.click(within(past).getByRole('button', { name: 'View details: Last week gallery night' }));
    const details = (await within(eventsPage()).findByRole('button', { name: 'Close details' })).closest('.panel');
    fireEvent.click(await within(details).findByRole('button', { name: 'Remove from My Plans: Last week gallery night' }));
    expect(await within(details).findByText('This event has ended.')).toBeTruthy();
    expect(within(details).queryByRole('button', { name: /Save to My Plans/ })).toBeNull();
  });
});

describe('Friends going in the whole app', () => {
  it("shows which friends are going, and opens a friend's plan from the Friends page", async () => {
    backend.follows = new Set(['1:2', '2:1', '3:1']); // Alex and Sam are friends; Pat follows Alex one way
    backend.plans.set(2, new Map([['sample-3', '2026-11-16T10:00:00Z']]));
    backend.plans.set(3, new Map([['sample-3', '2026-11-16T10:00:00Z']]));
    render(<App />);
    await logIn('alex');

    // The details view names Sam, not Pat.
    const card = (await within(eventsPage()).findByRole('heading', { name: 'North End food walk' })).closest('article');
    fireEvent.click(within(card).getByRole('button', { name: 'View details' }));
    const details = (await within(eventsPage()).findByRole('button', { name: 'Close details' })).closest('.panel');
    expect(await within(details).findByText('Sam is going')).toBeTruthy();

    // Friends page -> Sam's plans -> details on the Events page.
    goTo('Friends');
    const following = await screen.findByRole('region', { name: /^Following/ });
    expect(within(screen.getByRole('region', { name: /^Followers/ })).queryByRole('button', { name: 'See plans of @pat' })).toBeNull();
    fireEvent.click(within(following).getByRole('button', { name: 'See plans of @sam' }));
    const panel = await screen.findByRole('region', { name: "Sam's upcoming plans" });
    fireEvent.click(await within(panel).findByRole('button', { name: 'View details: North End food walk' }));
    await waitFor(() => expect(eventsPage().closest('[hidden]')).toBeNull());
    expect(screen.getByRole('button', { name: 'Events', current: 'page' })).toBeTruthy();
    expect(await within(eventsPage()).findByText('Sam is going')).toBeTruthy();
  });

  it('Sam sees Alex going once Alex saves the event', async () => {
    backend.follows = new Set(['1:2', '2:1']);
    render(<App />);
    await logIn('alex');
    const card = (await within(eventsPage()).findByRole('heading', { name: 'Harbor sunrise run' })).closest('article');
    fireEvent.click(within(card).getByRole('button', { name: /Save to My Plans/ }));
    await within(card).findByText('✓ In My Plans');
    await logOut();
    await logIn('sam');
    const samCard = (await within(eventsPage()).findByRole('heading', { name: 'Harbor sunrise run' })).closest('article');
    fireEvent.click(within(samCard).getByRole('button', { name: 'View details' }));
    expect(await within(eventsPage()).findByText('Alex is going')).toBeTruthy();
  });
});

describe('Private chat entry in the whole app', () => {
  it('uses the default private chat view to send, retry, and reload messages', async () => {
    backend.follows = new Set(['1:2', '2:1', '1:3']);
    const messagesPath = '/api/private-chats/1/messages';
    backend.failNext('POST', messagesPath, 503);
    render(<App />);
    await logIn('alex');
    goTo('Friends');
    const following = within(await screen.findByRole('region', { name: /^Following/ }));
    fireEvent.click(following.getByRole('button', { name: 'Message @sam' }));
    const alexChat = within(await screen.findByRole('region', { name: 'Private chat with Sam' }));
    fireEvent.change(await alexChat.findByLabelText('Message'), { target: { value: 'Meet at the event?' } });
    fireEvent.click(alexChat.getByRole('button', { name: 'Send', exact: true }));
    expect((await alexChat.findByRole('alert')).textContent).toBe('Simulated 503 failure.');
    fireEvent.click(alexChat.getByRole('button', { name: 'Retry send' }));
    expect(await alexChat.findByText('Meet at the event?')).toBeTruthy();
    const attempts = backend.callsTo('POST', messagesPath);
    expect(attempts).toHaveLength(2);
    expect(attempts[0].body).toEqual(attempts[1].body);
    expect(attempts[0].body.client_message_id).toMatch(/^[\da-f-]{36}$/i);

    await logOut();
    await logIn('sam');
    goTo('Friends');
    const samFollowing = within(await screen.findByRole('region', { name: /^Following/ }));
    fireEvent.click(samFollowing.getByRole('button', { name: 'Message @alex' }));
    const samChat = within(await screen.findByRole('region', { name: 'Private chat with Alex' }));
    expect(await samChat.findByText('Meet at the event?')).toBeTruthy();
    expect(samChat.getAllByText('Meet at the event?')).toHaveLength(1);

    await logOut();
    await logIn('pat');
    goTo('Friends');
    const patFollowers = within(await screen.findByRole('region', { name: /^Followers/ }));
    expect(patFollowers.queryByRole('button', { name: 'Message @alex' })).toBeNull();
  });

  it('opens the selected mutual friend’s chat and closes it after unfollowing', async () => {
    backend.follows = new Set(['1:2', '2:1', '1:3', '1:4', '4:1']);
    function MockChat({ conversation, currentUserId }) {
      return <p>Conversation {conversation.id} with @{conversation.friend.username} as user {currentUserId}</p>;
    }
    render(<App PrivateChatView={MockChat} />);
    await logIn('alex');
    goTo('Friends');
    const following = within(await screen.findByRole('region', { name: /^Following/ }));
    expect(following.queryByRole('button', { name: 'Message @pat' })).toBeNull();
    expect(following.getByRole('button', { name: 'See plans of @sam' })).toBeTruthy();

    fireEvent.click(following.getByRole('button', { name: 'Message @sam' }));
    const samChat = screen.getByRole('region', { name: 'Private chat with Sam' });
    expect(await within(samChat).findByText('Conversation 1 with @sam as user 1')).toBeTruthy();
    expect(backend.callsTo('POST', '/api/private-chats').at(-1).body).toEqual({ friend_id: 2 });
    fireEvent.click(within(samChat).getByRole('button', { name: 'Close chat' }));
    expect(screen.queryByRole('region', { name: 'Private chat with Sam' })).toBeNull();

    fireEvent.click(following.getByRole('button', { name: 'Message @sam' }));
    fireEvent.click(following.getByRole('button', { name: 'Message @bea' }));
    expect(screen.queryByRole('region', { name: 'Private chat with Sam' })).toBeNull();
    expect(await screen.findByText('Conversation 2 with @bea as user 1')).toBeTruthy();
    fireEvent.click(following.getByRole('button', { name: 'Unfollow @bea' }));
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Private chat with Bea' })).toBeNull());
    expect(following.queryByRole('button', { name: 'Message @bea' })).toBeNull();
  });

  it('retries opening a conversation after a server error', async () => {
    backend.follows = new Set(['1:2', '2:1']);
    backend.failNext('POST', '/api/private-chats', 503);
    function MockChat({ conversation }) {
      return <p>Opened conversation {conversation.id}</p>;
    }
    render(<App PrivateChatView={MockChat} />);
    await logIn('alex');
    goTo('Friends');
    const following = within(await screen.findByRole('region', { name: /^Following/ }));
    fireEvent.click(following.getByRole('button', { name: 'Message @sam' }));
    expect((await screen.findByRole('alert')).textContent).toBe('Simulated 503 failure.');

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('Opened conversation 1')).toBeTruthy();
    expect(backend.callsTo('POST', '/api/private-chats').map(({ body }) => body)).toEqual([
      { friend_id: 2 },
      { friend_id: 2 },
    ]);
  });
});

describe('Profile in the whole app', () => {
  it('updates the header right away and keeps the change after signing in again', async () => {
    render(<App />);
    await logIn('alex');
    goTo('Profile');
    fireEvent.change(await screen.findByLabelText('Display name'), { target: { value: 'Alex Park' } });
    fireEvent.click(screen.getByRole('checkbox', { name: 'Outdoors' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    expect((await screen.findByRole('status')).textContent).toBe('Profile saved.');
    expect(screen.getByText('Signed in as', { exact: false }).textContent).toBe('Signed in as Alex Park');

    // Leaving and reopening the page shows the saved values.
    goTo('Events');
    goTo('Profile');
    expect(screen.getByLabelText('Display name').value).toBe('Alex Park');
    expect(screen.getByRole('checkbox', { name: 'Outdoors' }).checked).toBe(true);

    await logOut();
    await logIn('alex');
    expect(screen.getByText('Signed in as', { exact: false }).textContent).toBe('Signed in as Alex Park');
    goTo('Profile');
    expect(screen.getByLabelText('Display name').value).toBe('Alex Park');
    // Sam is unchanged.
    expect(backend.users.find((user) => user.id === 2).display_name).toBe('Sam');
  });
});

describe('Chat cards in the whole app', () => {
  it('saves an event straight from a chat result and shows it in My Plans', async () => {
    render(<App />);
    await logIn('alex');
    fireEvent.change(await screen.findByLabelText('Your request'), { target: { value: 'food please' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    const results = await screen.findByRole('region', { name: 'Recommendation results' });
    fireEvent.click(await within(results).findByRole('button', { name: 'Save to My Plans: North End food walk' }));
    expect(await within(results).findByText('✓ In My Plans')).toBeTruthy();
    // The event list's card for the same event shows it too.
    const card = within(eventsPage()).getAllByRole('heading', { name: 'North End food walk' })
      .map((heading) => heading.closest('article')).find(Boolean);
    expect(within(card).getByText('✓ In My Plans')).toBeTruthy();
    // Clicking the card itself still opens the details.
    fireEvent.click(within(results).getByRole('button', { name: /^Food North End food walk/ }));
    const details = (await within(eventsPage()).findByRole('button', { name: 'Close details' })).closest('.panel');
    expect(await within(details).findByText('North End food walk')).toBeTruthy();
    goTo('My Plans');
    expect(await within(myPlansPage()).findByRole('heading', { name: 'North End food walk' })).toBeTruthy();
  });
});

