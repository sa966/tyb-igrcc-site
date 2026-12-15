export const localPreview = {
  scoreboard: {
    text: 'Live scoreboard data is unavailable in this local preview.',
    link: { label: 'View live scoreboard', href: 'https://scoreboard.tybigrcc.ng/' },
  },
  booking: {
    badgeLabel: 'Sample',
    appNote: 'Local preview only: tee-time availability is sample data and requests are saved locally, not sent to the club.',
  },
  membership: {
    plansNote: 'Showing published reference plans for local preview. Connect the membership service to submit an application.',
    formNote: 'These reference plans are for preview only. Connect the membership service before submitting.',
    plans: [
      { id: '550e8400-e29b-41d4-a716-446655440224', name: 'Corporate Membership', type: 'corporate', description: 'Corporate membership for up to 15 people', months: 12, price: 7_000_000, benefits: [] as string[] },
      { id: '550e8400-e29b-41d4-a716-446655440223', name: 'Family Membership', type: 'family', description: 'Family membership for up to 4 people', months: 12, price: 1_500_000, benefits: [] as string[] },
      { id: '550e8400-e29b-41d4-a716-446655440221', name: 'Individual Female Membership', type: 'individual', description: 'Annual membership for individual female members', months: 12, price: 800_000, benefits: [] as string[] },
      { id: '550e8400-e29b-41d4-a716-446655440222', name: 'Individual Male Membership', type: 'individual', description: 'Annual membership for individual male members', months: 12, price: 1_000_000, benefits: [] as string[] },
      { id: '550e8400-e29b-41d4-a716-446655440229', name: 'Junior Membership', type: 'junior', description: 'Junior membership for members 18 years and below', months: 12, price: 100_000, benefits: [] as string[] },
    ],
  },
  news: {
    notice: 'Showing published news for local preview. Connect the club backend for live updates.',
    articleNotice: 'This is a published article included for local preview. Connect the club backend for live news.',
    post: {
      title: 'On arrival: show your QR code to the Starter',
      summary: "Your payment confirmation (QR code) is your check-in. Show it at the Starter's desk before you tee off.",
      body: [
        'Dear TYB Members,',
        'Before your round, open Bookings in the TYB app and show your payment confirmation QR code at the Starter’s desk. The Starter will scan it to complete your check-in.',
        'Check-in opens one hour before your tee time. Keep your phone charged, or save a screenshot of the QR code before you arrive.',
        'New to the app? Use the quick guide in the app to get started.',
        'Thank you, and enjoy your round. TYB-IGRCC Management',
      ].join('\n\n'),
      category: 'general',
      imageUrl: 'https://api.tybigrcc.ng/s3/public/61eb96e1f22a4a249328637d4ec64fbd.jpg',
      publishedAt: '2026-10-13T04:34:29.905Z',
    },
  },
};
