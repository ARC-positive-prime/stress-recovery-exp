function makoto_pipeline_and_alpha()
% Makoto's preprocessing pipeline (import -> 1Hz HPF -> 50Hz notch ->
% clean_rawdata/ASR -> interpolate -> average reference -> ICA -> ICLabel
% artifact rejection) run on the single continuous ~80-min recording that
% spans all three sessions (neutral/positive/negative image-set
% conditions), followed by frontal alpha (8-13 Hz) power analysis per
% experiment phase per condition.
%
% Frontal ROI: Fp1, Fp2, F3, F4, Fz (per user selection).
% Mains frequency: 50 Hz (per user selection, Australia).

t0 = tic;
root = 'C:\Users\ARCLP\Documents\Code\MIST-stress';
eeglab_root = 'C:\Users\ARCLP\Documents\MATLAB\eeglab2025.1.0';
addpath(genpath(fullfile(eeglab_root, 'plugins', 'xdfimport1.2')));
addpath(genpath(fullfile(eeglab_root, 'plugins', 'clean_rawdata')));
addpath(genpath(fullfile(eeglab_root, 'plugins', 'ICLabel')));
addpath(genpath(fullfile(eeglab_root, 'plugins', 'firfilt')));
addpath(genpath(fullfile(eeglab_root, 'functions')));
addpath(eeglab_root);

eeglab('nogui');

xdf_file = fullfile(root, 'data', 'eeg', 'eeg_reconstructed.xdf');
out_dir  = fullfile(root, 'analysis', 'output');
if ~exist(out_dir, 'dir'); mkdir(out_dir); end

fprintf('[%.1fs] Loading %s ...\n', toc(t0), xdf_file);
EEG = eeg_load_xdf(xdf_file, 'streamtype', 'EEG');
EEG = eeg_checkset(EEG);
fprintf('[%.1fs] Loaded: %d chans, %d pnts, srate=%g, %d events\n', ...
    toc(t0), EEG.nbchan, EEG.pnts, EEG.srate, numel(EEG.event));

orig_chanlocs = EEG.chanlocs; % keep original 32-channel locations for interpolation later

% ---------------------------------------------------------------------
% Makoto's pipeline
% ---------------------------------------------------------------------

% 1) High-pass filter at 1 Hz
fprintf('[%.1fs] High-pass filtering (1 Hz)...\n', toc(t0));
EEG = pop_eegfiltnew(EEG, 'locutoff', 1);

% 2) Notch filter at 50 Hz mains (band-stop 47-53 Hz; no CleanLine plugin installed)
fprintf('[%.1fs] Notch filtering (47-53 Hz, 50Hz mains)...\n', toc(t0));
EEG = pop_eegfiltnew(EEG, 'locutoff', 47, 'hicutoff', 53, 'revfilt', 1);

% 3) clean_rawdata: bad-channel removal + ASR burst correction
%    (Highpass disabled here since already high-pass filtered above)
fprintf('[%.1fs] Running clean_artifacts (bad channel removal + ASR)...\n', toc(t0));
EEG_before_clean = EEG;
EEG = clean_artifacts(EEG, ...
    'Highpass', 'off', ...
    'FlatlineCriterion', 5, ...
    'ChannelCriterion', 0.8, ...
    'LineNoiseCriterion', 4, ...
    'BurstCriterion', 5, ...
    'WindowCriterion', 0.25, ...
    'BurstRejection', 'off'); % keep ASR-corrected data rather than rejecting windows outright

removed_labels = setdiff({EEG_before_clean.chanlocs.labels}, {EEG.chanlocs.labels});
fprintf('[%.1fs] clean_artifacts removed %d channel(s): %s\n', toc(t0), ...
    numel(removed_labels), strjoin(removed_labels, ', '));

% 4) Interpolate removed channels back using original chanlocs
fprintf('[%.1fs] Interpolating missing channels back to full 32-channel montage...\n', toc(t0));
EEG = pop_interp(EEG, orig_chanlocs, 'spherical');

% 5) Re-reference to average
fprintf('[%.1fs] Re-referencing to average...\n', toc(t0));
EEG = pop_reref(EEG, []);

% 6) ICA (extended infomax)
fprintf('[%.1fs] Running ICA (extended infomax) on %d chans x %d pnts...\n', toc(t0), EEG.nbchan, EEG.pnts);
EEG = pop_runica(EEG, 'icatype', 'runica', 'extended', 1, 'interrupt', 'off');
fprintf('[%.1fs] ICA done.\n', toc(t0));

% 7) ICLabel classification
fprintf('[%.1fs] Running ICLabel...\n', toc(t0));
EEG = pop_iclabel(EEG, 'default');

% 8) Flag & remove artifact components: Muscle/Eye/Heart/Line/Channel >= 0.7 prob
%    Order: [Brain, Muscle, Eye, Heart, Line Noise, Channel Noise, Other]
thresh = [0 0; 0.7 1; 0.7 1; 0.7 1; 0.7 1; 0.7 1; 0 0];
EEG = pop_icflag(EEG, thresh);
rej_comps = find(EEG.reject.gcompreject);
fprintf('[%.1fs] Flagged %d/%d components as artifacts, removing...\n', toc(t0), numel(rej_comps), size(EEG.icaweights,1));
classes = {'Brain','Muscle','Eye','Heart','Line','Channel','Other'};
[~, comp_class] = max(EEG.etc.ic_classification.ICLabel.classifications, [], 2);
for k = 1:numel(rej_comps)
    c = rej_comps(k);
    fprintf('    IC%d -> %s (p=%.2f)\n', c, classes{comp_class(c)}, ...
        EEG.etc.ic_classification.ICLabel.classifications(c, comp_class(c)));
end
EEG = pop_subcomp(EEG, rej_comps, 0);

fprintf('[%.1fs] Saving cleaned dataset...\n', toc(t0));
EEG = pop_saveset(EEG, 'filename', 'eeg_cleaned.set', 'filepath', fullfile(root, 'data', 'eeg'));

% ---------------------------------------------------------------------
% Phase / condition segmentation + frontal alpha power
% ---------------------------------------------------------------------

% Same wall-clock <-> LSL-clock anchor used in scripts/reconstruct_markers.py
ANCHOR_WALL = datetime(2026,7,1,12,35,2);
ANCHOR_LSL  = 6948.164418754526;      % Android_EEG stream's first sample LSL timestamp
EEG_LAST_LSL = 11733.176275069447;    % Android_EEG stream's last actual sample LSL timestamp

wall2lsl = @(dt) ANCHOR_LSL + seconds(dt - ANCHOR_WALL);
lsl2idx  = @(lsl_t) round((lsl_t - ANCHOR_LSL) * EEG.srate) + 1;

% Phase boundaries per session, read directly from Experiment_*.log files.
% Each row: session, condition, 6 phase-start datetimes + an end-of-recording estimate.
sessions = struct();

sessions(1).session = 2; sessions(1).condition = 'neutral';
sessions(1).bounds = [ ...
    datetime(2026,7,1,12,43,17.421), ... % Phase 1 Blank baseline start
    datetime(2026,7,1,12,45,17.423), ... % Phase 2 MIST L5 start
    datetime(2026,7,1,12,50,49.728), ... % Phase 3 Task-Switch (post-stress) start
    datetime(2026,7,1,12,54,12.574), ... % Phase 4 Image Viewing start
    datetime(2026,7,1,12,59,24.681), ... % Phase 5 Blank screen start
    datetime(2026,7,1,13, 4,24.682), ... % Phase 6 Task-Switch (recovery) start
    datetime(2026,7,1,13, 7,34.000)];    % Phase 6 end (last reconstructed TaskSwitch event + buffer)

sessions(2).session = 3; sessions(2).condition = 'positive';
sessions(2).bounds = [ ...
    datetime(2026,7,1,13, 8,23.108), ...
    datetime(2026,7,1,13,10,23.112), ...
    datetime(2026,7,1,13,16,20.859), ...
    datetime(2026,7,1,13,19,27.928), ...
    datetime(2026,7,1,13,24,36.349), ...
    datetime(2026,7,1,13,29,36.354), ...
    datetime(2026,7,1,13,32,27.000)];

sessions(3).session = 4; sessions(3).condition = 'negative';
sessions(3).bounds = [ ...
    datetime(2026,7,1,13,33,14.361), ...
    datetime(2026,7,1,13,35,14.367), ...
    datetime(2026,7,1,13,40, 7.889), ...
    datetime(2026,7,1,13,43, 1.518), ...
    datetime(2026,7,1,13,48, 7.593), ...
    datetime(2026,7,1,13,53, 7.602), ...
    datetime(2026,7,1,13,55,58.000)];  % nominal end (session 4's Phase 6 is truncated by recording end, see below)

phase_names = {'blank_baseline','mist_stress','taskswitch_poststress', ...
               'image_viewing','blank_recovery','taskswitch_recovery'};

frontal_labels = {'Fp1','Fp2','F3','F4','Fz'};
frontal_idx = find(ismember({EEG.chanlocs.labels}, frontal_labels));
fprintf('[%.1fs] Frontal ROI channels found: %s (n=%d)\n', toc(t0), ...
    strjoin({EEG.chanlocs(frontal_idx).labels}, ','), numel(frontal_idx));

results = {}; % rows: session, condition, phase, start_s, end_s, duration_s, truncated, alpha_power_uv2, alpha_power_log10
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
        if lsl_start > EEG_LAST_LSL
            % Entire phase falls outside the actual recorded EEG range
            row = row + 1;
            results(row,:) = {s.session, s.condition, phase_names{pi}, NaN, NaN, 0, true, NaN, NaN}; %#ok<AGROW>
            continue
        end

        idx_start = max(1, lsl2idx(lsl_start));
        idx_end   = min(EEG.pnts, lsl2idx(lsl_end));

        dur_s = (idx_end - idx_start) / EEG.srate;
        row = row + 1;
        if idx_end - idx_start < 10 * EEG.srate  % require >=10s of data
            results(row,:) = {s.session, s.condition, phase_names{pi}, idx_start, idx_end, dur_s, true, NaN, NaN}; %#ok<AGROW>
            continue
        end

        seg = EEG.data(frontal_idx, idx_start:idx_end); % [chans x samples]

        % Welch PSD per channel, 2-second Hamming windows, 50% overlap
        win = round(2 * EEG.srate);
        nov = round(win / 2);
        nfft = win;
        alpha_pows = zeros(1, numel(frontal_idx));
        for c = 1:numel(frontal_idx)
            [pxx, f] = pwelch(double(seg(c,:)), hamming(win), nov, nfft, EEG.srate);
            band = f >= 8 & f <= 13;
            alpha_pows(c) = trapz(f(band), pxx(band)); % band power, uV^2
        end
        alpha_power = mean(alpha_pows);
        alpha_power_log10 = 10*log10(alpha_power);

        results(row,:) = {s.session, s.condition, phase_names{pi}, idx_start, idx_end, dur_s, truncated, alpha_power, alpha_power_log10}; %#ok<AGROW>
    end
end

% ---------------------------------------------------------------------
% Write results
% ---------------------------------------------------------------------
T = cell2table(results, 'VariableNames', ...
    {'session','condition','phase','idx_start','idx_end','duration_s','truncated','frontal_alpha_power_uv2','frontal_alpha_power_db'});
csv_path = fullfile(out_dir, 'frontal_alpha_power.csv');
writetable(T, csv_path);
fprintf('[%.1fs] Wrote results to %s\n', toc(t0), csv_path);
disp(T);

fprintf('[%.1fs] DONE.\n', toc(t0));
end
