import { createClient } from '@supabase/supabase-js'

const supabaseUrl     = import.meta.env.VITE_SUPABASE_URL
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY

// Accept both key formats Supabase issues:
//   Legacy JWT  : eyJhbGci...  (three base64 segments separated by dots)
//   New short key: sb_publishable_...  (opaque string, no dots)
const urlOk = typeof supabaseUrl === 'string' && supabaseUrl.startsWith('https://')
const keyOk = typeof supabaseAnonKey === 'string' &&
              supabaseAnonKey.length > 10 &&
              !supabaseAnonKey.includes('PASTE_YOUR') &&
              !supabaseAnonKey.includes('REPLACE_WITH') &&
              supabaseAnonKey !== 'your_supabase_anon_publishable_key_here'

if (!urlOk || !keyOk) {
  console.error(
    '[supabaseClient] Missing Supabase credentials in frontend/.env\n' +
    '  Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY to your real project values.'
  )
}

export const supabase = createClient(
  urlOk ? supabaseUrl     : 'https://placeholder.supabase.co',
  keyOk ? supabaseAnonKey : 'placeholder-key',
)
