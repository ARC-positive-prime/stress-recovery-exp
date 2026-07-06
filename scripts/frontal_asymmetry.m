function frontal_asymmetry()
% F3 vs F4 frontal alpha asymmetry per phase per condition, computed on the
% already Makoto-cleaned dataset (data/eeg/eeg_cleaned.set). Reuses the same
% phase boundaries / wall<->LSL anchor as makoto_pipeline_and_alpha.m.

t0 = tic;
root = 'C:\Users\ARCLP\Documents\Code\MIST-stress';
eeglab_root = 'C:\Users\ARCLP\Documents\MATLAB\eeglab2025.1.0';
addpath(genpath(fullfile(eeglab_root, 'plugins', 'xdfimport1.2')));
addpath(genpath(fullfile(eeglab_root, 'functions')));
addpath(eeglab_root);

out_dir = fullfile(root, 'analysis', 'output');
EEG = pop_loadset('filename', 'eeg_cleaned.set', 'filepath', fullfile(root, 'data', 'eeg'));
fprintf('[%.1fs] Loaded cleaned set: %d chans, %d pnts, srate=%g\n', toc(t0), EEG.nbchan, EEG.pnts, EEG.srate);

ANCHOR_WALL = datetime(2026,7,1,12,35,2);
ANCHOR_LSL  = 6948.164418754526;
EEG_LAST_LSL = 11733.176275069447;

wall2lsl = @(dt) ANCHOR_LSL + seconds(dt - ANCHOR_WALL);
lsl2idx  = @(lsl_t) round((lsl_t - ANCHOR_LSL) * EEG.srate) + 1;

sessions = struct();
sessions(1).session = 2; sessions(1).condition = 'neutral';
sessions(1).bounds = [ ...
    datetime(2026,7,1,12,43,17.421), datetime(2026,7,1,12,45,17.423), ...
    datetime(2026,7,1,12,50,49.728), datetime(2026,7,1,12,54,12.574), ...
    datetime(2026,7,1,12,59,24.681), datetime(2026,7,1,13, 4,24.682), ...
    datetime(2026,7,1,13, 7,34.000)];
sessions(2).session = 3; sessions(2).condition = 'positive';
sessions(2).bounds = [ ...
    datetime(2026,7,1,13, 8,23.108), datetime(2026,7,1,13,10,23.112), ...
    datetime(2026,7,1,13,16,20.859), datetime(2026,7,1,13,19,27.928), ...
    datetime(2026,7,1,13,24,36.349), datetime(2026,7,1,13,29,36.354), ...
    datetime(2026,7,1,13,32,27.000)];
sessions(3).session = 4; sessions(3).condition = 'negative';
sessions(3).bounds = [ ...
    datetime(2026,7,1,13,33,14.361), datetime(2026,7,1,13,35,14.367), ...
    datetime(2026,7,1,13,40, 7.889), datetime(2026,7,1,13,43, 1.518), ...
    datetime(2026,7,1,13,48, 7.593), datetime(2026,7,1,13,53, 7.602), ...
    datetime(2026,7,1,13,55,58.000)];

phase_names = {'blank_baseline','mist_stress','taskswitch_poststress', ...
               'image_viewing','blank_recovery','taskswitch_recovery'};

f3_idx = find(strcmp({EEG.chanlocs.labels}, 'F3'));
f4_idx = find(strcmp({EEG.chanlocs.labels}, 'F4'));
fprintf('[%.1fs] F3 idx=%d, F4 idx=%d\n', toc(t0), f3_idx, f4_idx);

results = {};
row = 0;
for si = 1:numel(sessions)
    s = sessions(si);
    for pi = 1:numel(phase_names)
        t_start = s.bounds(pi);
        t_end   = s.bounds(pi+1);
        lsl_start = wall2lsl(t_start);
        lsl_end   = wall2lsl(t_end);
        truncated = false;
        if lsl_end > EEG_LAST_LSL
            lsl_end = EEG_LAST_LSL;
            truncated = true;
        end
        row = row + 1;
        if lsl_start > EEG_LAST_LSL
            results(row,:) = {s.session, s.condition, phase_names{pi}, 0, true, NaN, NaN, NaN}; %#ok<AGROW>
            continue
        end
        idx_start = max(1, lsl2idx(lsl_start));
        idx_end   = min(EEG.pnts, lsl2idx(lsl_end));
        dur_s = (idx_end - idx_start) / EEG.srate;
        if idx_end - idx_start < 10 * EEG.srate
            results(row,:) = {s.session, s.condition, phase_names{pi}, dur_s, true, NaN, NaN, NaN}; %#ok<AGROW>
            continue
        end

        win = round(2 * EEG.srate); nov = round(win/2); nfft = win;
        [pxx3, f] = pwelch(double(EEG.data(f3_idx, idx_start:idx_end)), hamming(win), nov, nfft, EEG.srate);
        [pxx4, ~] = pwelch(double(EEG.data(f4_idx, idx_start:idx_end)), hamming(win), nov, nfft, EEG.srate);
        band = f >= 8 & f <= 13;
        p3 = trapz(f(band), pxx3(band));
        p4 = trapz(f(band), pxx4(band));
        asym = log(p4) - log(p3); % standard FAA index: ln(right) - ln(left)

        results(row,:) = {s.session, s.condition, phase_names{pi}, dur_s, truncated, p3, p4, asym}; %#ok<AGROW>
    end
end

T = cell2table(results, 'VariableNames', ...
    {'session','condition','phase','duration_s','truncated','f3_alpha_power_uv2','f4_alpha_power_uv2','asymmetry_ln_f4_minus_ln_f3'});
csv_path = fullfile(out_dir, 'frontal_alpha_asymmetry.csv');
writetable(T, csv_path);
fprintf('[%.1fs] Wrote %s\n', toc(t0), csv_path);
disp(T);
end
