import { createClient } from '@supabase/supabase-js'

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY

// Validate config at startup. We warn instead of throwing so the React tree
// still mounts and the user sees the proper error message in the UI rather
// than a blank page or an unhandled crash.
const urlOk  = typeof supabaseUrl === 'string' && supabaseUrl.startsWith('https://')
// A valid Supabase anon/publishable key is a JWT: three base64 segments
// separated by dots. Reject the placeholder "REPLACE_WITH_REAL_KEY" value.
const keyOk  = typeof supabaseAnonKey === 'string' &&
               supabaseAnonKey.split('.').length === 3 &&
               !supabaseAnonKey.includes('REPLACE_WITH_REAL_KEY')

if (!urlOk || !keyOk) {
  console.error(
    '[supabaseClient] ❌ Invalid or missing Supabase credentials in frontend/.env.\n' +
    '  VITE_SUPABASE_URL   must be your project URL  (https://<ref>.supabase.co)\n' +
    '  VITE_SUPABASE_ANON_KEY must be your anon/publishable key (a JWT, not a placeholder).\n' +
    '  Current values:\n' +
    `    VITE_SUPABASE_URL      = ${supabaseUrl}\n` +
    `    VITE_SUPABASE_ANON_KEY = ${supabaseAnonKey}\n` +
    '  Get the correct key from: Supabase dashboard → Settings → API → Project API keys → anon/public'
  )
}

// Always export a client so the module resolves. Auth calls will return
// "Failed to fetch" until real credentials are provided, which surfaces
// through the existing error handling in Login.jsx / Signup.jsx.
export const supabase = createClient(
  urlOk  ? supabaseUrl    : 'https://placeholder.supabase.co',
  keyOk  ? supabaseAnonKey : 'placeholder.placeholder.placeholder',
)
