import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';

const range = (mean) => ({ mean, min: mean, max: mean });
let incident;

beforeEach(() => {
  incident = { id: 7, created_at: '2026-01-01T10:00:00+00:00', source: 'webcam', detail: 'Live monitoring', probability: 0.97, status: 'new' };
  global.fetch = jest.fn(async (url, options = {}) => {
    const routes = {
      '/api/health': { metrics: { threshold: 0.9, cross_validation: { sensitivity: range(0.94), specificity: range(0.925) } } },
      '/api/samples': [{ id: 'fall-01', title: 'Fall while walking' }],
      '/api/samples/fall-01/analyze': {
        fall_detected: true, person_seen: true, alarms: [{ t: 1, probability: 0.95 }],
        timeline: [{ t: 0, person: true, probability: null }, { t: 1, person: true, probability: 0.95 }],
      },
    };
    if (options.method === 'PATCH') {
      incident = { ...incident, ...JSON.parse(options.body) };
      return { ok: true, status: 200, json: async () => incident };
    }
    const incidents = { incidents: [incident], counts: { new: 0, confirmed: 0, false_alarm: 0, [incident.status]: 1 } };
    return { ok: true, status: 200, json: async () => routes[url] || incidents };
  });
});

test('an incident can be marked as a false alarm', async () => {
  render(<App />);
  userEvent.click(await screen.findByRole('button', { name: 'False alarm' }));
  expect(await screen.findByRole('button', { name: 'Undo review' })).toBeInTheDocument();
});

test('analyzing a sample shows the verdict and timeline', async () => {
  render(<App />);
  userEvent.click(screen.getByRole('button', { name: 'Recorded video' }));
  userEvent.click(await screen.findByRole('button', { name: 'Fall while walking' }));
  expect(await screen.findByText('⚠ Fall detected')).toBeInTheDocument();
  expect(screen.getByRole('img', { name: /1 alarm/ })).toBeInTheDocument();
});

test('explains when the backend is down', async () => {
  global.fetch = jest.fn().mockRejectedValue(new TypeError('Failed to fetch'));
  render(<App />);
  expect(await screen.findByText(/Is the backend running/)).toBeInTheDocument();
});
