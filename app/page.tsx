'use client';

import { useState, ChangeEvent, FormEvent } from 'react';
import Image from "next/image"
  
const Home = () => {
  const [file, setFile] = useState<File | null>(null);
  const [musicLink, setMusicLink] = useState<string>('');
  const [modelFilename, setModelFilename] = useState<string>('bs_roformer_karaoke_frazer_becruily.ckpt');
  const [message, setMessage] = useState<string>('');
  const [jobNotice, setJobNotice] = useState<string>('');
  const [processing, setProcessing] = useState<boolean>(false);
  const [alphabet, setAlphabet] = useState<string>('kanjitokana');
  const [transcriptionMode, setTranscriptionMode] = useState<string>('qwen');
  const [translation, setTranslation] = useState<string>('null');
  const [currentStep, setCurrentStep] = useState<number>(0);
  const [completedSteps, setCompletedSteps] = useState<number>(0);
  const [stageProgress, setStageProgress] = useState<number | null>(null);
  const [stepElapsedSeconds, setStepElapsedSeconds] = useState<number>(0);
  const [jobStage, setJobStage] = useState<string>('');
  const [audioOutput, setAudioOutput] = useState<string>('');

  const formatRemainingTime = (seconds: number) => {
    const totalSeconds = Math.max(0, Math.ceil(seconds));
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const remainingSeconds = totalSeconds % 60;
    if (hours > 0) {
      return `${hours}:${String(minutes).padStart(2, '0')}:${String(remainingSeconds).padStart(2, '0')}`;
    }
    return `${minutes}:${String(remainingSeconds).padStart(2, '0')}`;
  };

  const estimatedRemainingSeconds =
    stageProgress !== null &&
    stageProgress >= 5 &&
    stageProgress < 100 &&
    stepElapsedSeconds >= 1
      ? stepElapsedSeconds * (100 - stageProgress) / stageProgress
      : null;

  const resetStates = () => {
    setProcessing(false);
    setCurrentStep(0);
    setCompletedSteps(0);
    setStageProgress(null);
    setStepElapsedSeconds(0);
    setJobStage('');
    setJobNotice('');
  }

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      setFile(e.target.files[0]);
    }
  };

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!file && musicLink.length === 0) {
      setMessage('Please select a file to upload.');
      return;
    }

    const separationForm = new FormData();
    if (musicLink.length > 0) separationForm.append('musicLink', musicLink);
    else if (file) separationForm.append('file', file);
    separationForm.append('model_filename', modelFilename);
    separationForm.append('alphabet', alphabet);
    separationForm.append('transcription_mode', transcriptionMode);
    separationForm.append('translation', translation);

    try {
      setProcessing(true);
      setMessage('');
      setJobNotice('');
      setAudioOutput('');
      setCurrentStep(1);
      setCompletedSteps(0);
      setStageProgress(null);
      setStepElapsedSeconds(0);
      setJobStage('Starting');

      const startResponse = await fetch('/api/jobs', {
        method: 'POST',
        body: separationForm,
      });
      const startResult = await startResponse.json();
      if (!startResponse.ok) {
        throw new Error(startResult.error ?? 'Unable to start processing.');
      }

      while (true) {
        const statusResponse = await fetch(
          `/api/jobs/${encodeURIComponent(startResult.job_id)}`,
          { cache: 'no-store' },
        );
        const status = await statusResponse.json();
        if (!statusResponse.ok) {
          throw new Error(status.error ?? 'Unable to read processing status.');
        }

        setCompletedSteps(status.completed_steps);
        setStageProgress(
          typeof status.stage_progress === 'number'
            ? status.stage_progress
            : null,
        );
        setStepElapsedSeconds(
          typeof status.step_elapsed_seconds === 'number'
            ? status.step_elapsed_seconds
            : 0,
        );
        setCurrentStep(Math.min(status.completed_steps + 1, 3));
        setJobStage(status.stage);
        setJobNotice(
          typeof status.notice === 'string' ? status.notice : '',
        );

        if (status.status === 'failed') {
          throw new Error(status.error ?? 'Processing failed.');
        }
        if (status.status === 'completed') {
          setAudioOutput(status.result.video);
          setMessage(
            `Success! Separation time: ${status.result.separation_time}, Transcription time: ${status.result.transc_time}, Render time: ${status.result.render_time}`,
          );
          resetStates();
          break;
        }

        await new Promise((resolve) => setTimeout(resolve, 1000));
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Processing failed.');
      resetStates();
    }
  };

  return (
    <div className='relative flex min-h-screen flex-col justify-center overflow-hidden bg-gray-50 py-6'>
      <div className="absolute inset-0 bg-center [mask-image:linear-gradient(180deg,white,rgba(255,255,255,0))]"></div>
      <div className='relative w-[740px] mx-auto bg-white px-6 pt-10 pb-8 shadow-xl ring-1 ring-gray-900/5 rounded-lg'>
        <div className='mx-auto text-black'>
          <a href="https://github.com/ValentinChanter/KaraOK" target="_blank" className='flex flex-row justify-center mb-8'>
            <Image src="/logo.png" width={300} height={200} alt="KaraOK"/>
          </a>
            <form onSubmit={handleSubmit}>
              <div className='mx-4 shadow-md px-8 py-4 rounded-lg flex flex-row justify-between mb-2'>
                <label className='text-lg font-semibold'>1. Choose an audio file</label>
                <div className='flex flex-col'>
                  <input type="file" onChange={handleFileChange} accept=".mp3" />
                  <div className='relative flex py-1 items-center'>
                    <div className='flex-grow border-t border-gray-400'></div>
                    <span className='flex-shrink mx-4 text-gray-400'>or</span>
                    <div className='flex-grow border-t border-gray-400'></div>
                  </div>
                  <div className='flex flex-row'>
                    <div className='mr-2 flex flex-col justify-center'>
                      <label className='text-sm'>Link:</label>
                    </div>
                    <input className='border rounded-md bg-slate-100 px-2 py-1' type="text" value={musicLink} onChange={(e) => setMusicLink(e.target.value)} />
                  </div>
                </div>
              </div>
              <div className='mx-4 shadow-md px-8 py-4 rounded-lg flex flex-row justify-between mb-2'>
                <label htmlFor="model" className='text-lg font-semibold'>2. Choose an instrumental</label>
                <select className="p-2 rounded-md bg-slate-100 w-1/2" name="model" id="model" value={modelFilename} onChange={(e) => setModelFilename(e.target.value)}>
                    <option value="bs_roformer_karaoke_frazer_becruily.ckpt">Instrumental with back vocals</option>
                    <option value="model_bs_roformer_ep_317_sdr_12.9755.ckpt">Instrumental only</option>
                </select>
              </div>
              <div className='mx-4 shadow-md px-8 py-4 rounded-lg flex flex-row justify-between mb-2'>
                <div className='flex flex-col'>
                  <label htmlFor="alphabet" className='text-lg font-semibold'>3. Choose an alphabet</label>
                  <p>(for Japanese songs)</p>
                </div>
                <select className="p-2 rounded-md bg-slate-100 w-1/2" name="alphabet" id="alphabet" value={alphabet} onChange={(e) => setAlphabet(e.target.value)}>
                    <option value="kanjitokana">Kanji and kana</option>
                    <option value="romaji">Rōmaji</option>
                </select>
              </div>
              <div className='mx-4 shadow-md px-8 py-4 rounded-lg flex flex-row justify-between mb-2'>
                <div className='flex flex-col'>
                  <label htmlFor="transcriptionMode" className='text-lg font-semibold'>4. Choose transcription model(s)</label>
                  <p>Falls back to the next model if the selected model hallucinates</p>
                  <p className='text-sm text-gray-500'>Kotoba-Whisper is Japanese-only</p>
                </div>
                <select
                  className="p-2 rounded-md bg-slate-100 w-1/2"
                  name="transcription_mode"
                  id="transcriptionMode"
                  value={transcriptionMode}
                  onChange={(e) => setTranscriptionMode(e.target.value)}
                >
                    <option value="qwen">1 model (Qwen3-ASR)</option>
                    <option value="whisper">1 model (Whisper Large-v3)</option>
                    <option value="kotoba">1 model (Kotoba-Whisper v2.0)</option>
                    <option value="qwen_whisper">2 models (Qwen3-ASR + Whisper Large-v3)</option>
                    <option value="qwen_whisper_kotoba">3 models (Qwen3-ASR + Whisper + Kotoba-Whisper)</option>
                </select>
              </div>
              <div className='mx-4 shadow-md px-8 py-4 rounded-lg flex flex-row justify-between mb-2'>
                <div className='flex flex-col'>
                  <label htmlFor="translation" className='text-lg font-semibold'>5. Choose a translation</label>
                  <p>(optional)</p>
                </div>
                <select className="p-2 rounded-md bg-slate-100 w-1/2" name="translation" id="translation" value={translation} onChange={(e) => setTranslation(e.target.value)}>
                    <option value="null">No translation</option>
                    <option value="en">English</option>
                    <option value="ja">Japanese</option>
                    <option value="fr">French</option>
                    <option value="es">Spanish</option>
                </select>
              </div>
              <div className={`mx-4 mt-6 flex flex-row justify-center rounded-full shadow-lg ${processing ? "bg-slate-500" : "bg-[#ffdc5e]"}`}>
                <button className='text-white w-full h-full py-4 text-3xl font-bold' disabled={processing}>OK!</button>
              </div>
            </form>
            <div className={`mx-4 mt-6${currentStep === 0 ? " hidden" : ""}`}>
              <div
                role="progressbar"
                aria-label={`Processing step ${currentStep} of 3`}
                aria-valuemin={0}
                aria-valuemax={3}
                aria-valuenow={
                  stageProgress === null
                    ? undefined
                    : completedSteps + stageProgress / 100
                }
                className="flex h-6 gap-1 overflow-hidden rounded-full bg-[#fff0b4] dark:bg-[#5e5b52]"
              >
                {[0, 1, 2].map((step) => {
                  const isCurrent = step === currentStep - 1;
                  const fillPercent =
                    step < completedSteps
                      ? 100
                      : isCurrent
                        ? stageProgress ?? 100
                        : 0;
                  return (
                    <div key={step} className="flex-1 bg-transparent">
                      <div
                        className={`h-full bg-[#ffdc5e] ${
                          isCurrent && stageProgress === null
                            ? 'animate-pulse'
                            : 'transition-all duration-700 ease-linear'
                        }`}
                        style={{ width: `${fillPercent}%` }}
                      />
                    </div>
                  );
                })}
              </div>
              <p className="mt-2 text-center text-sm" aria-live="polite">
                Step {currentStep}/3: {jobStage}
                {stageProgress === 100
                  ? ' - finishing this step'
                  : estimatedRemainingSeconds === null
                  ? ' - estimating time remaining'
                  : ` - about ${formatRemainingTime(estimatedRemainingSeconds)} left in this step`}
              </p>
            </div>
            <div className={`mx-4 mt-6 flex flex-row justify-center rounded-full shadow-lg bg-[#ffdc5e]${audioOutput ? "" : " hidden"}`}>
              <a className='text-white w-full h-full py-4 text-3xl font-bold text-center' href={audioOutput} download>Download</a>
            </div>
            <div className={`mx-4 mt-6 flex flex-row justify-center${message || jobNotice ? "" : " hidden"}`}>
              <p className='w-full h-full py-4 text-md text-center' aria-live="polite">
                {message || jobNotice}
              </p>
            </div>
        </div>
      </div>
    </div>
  );
};

export default Home;
